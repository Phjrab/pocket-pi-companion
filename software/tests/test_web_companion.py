"""Web dialogue routing and lifecycle with synthetic Korean turns and audio."""
from collections import deque
from contextlib import contextmanager
from importlib.resources import files
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import monotonic, sleep
import unittest
from unittest.mock import patch
import wave

from flask import Flask

from pocket_pi.chat_provider import ChatProviderStore, ProviderError
from pocket_pi.persona_speech import USAGI_REPLY_GRAMMAR, is_usagi_call
from pocket_pi.voice import VoiceError
from pocket_pi.web.companion import register
from pocket_pi.web.state import DeskState


FOLLOW_UP = "우리 이야기 계속하자."
EXPLANATION = "종이비행기가 뜨는 원리를 설명해 줘."
LIGHT = "지금 방 안 조도는 몇 lx야?"
MADE_FOOD = "오늘 처음으로 혼자 김밥을 만들었어!"
RECALL_FOOD = "아까 내가 만든 음식이 뭐였지?"


def write_wav(path, rate=16000):
    with wave.open(str(path), "wb") as stream:
        stream.setparams((1, 2, rate, 0, "NONE", ""))
        stream.writeframes(b"\x00\x20" * 16)


class FakeVoice:
    def __init__(self):
        self.transcripts = deque()
        self.captures = []
        self.spoken = []
        self.played = []
        self.output_error = None

    def capture(self, path, token, on_started):
        on_started()
        self.captures.append(path)
        write_wav(path)

    def transcribe(self, path, token):
        return self.transcripts.popleft()

    def synthesize(self, text, path, token):
        self.spoken.append(text)
        if self.output_error == "tts":
            raise VoiceError("fixture synthesis failure")
        write_wav(path, rate=22050)

    def play(self, path, token, on_started):
        on_started()
        self.played.append(path)
        if self.output_error == "play":
            raise VoiceError("fixture playback failure")


def model_response(http, content="종이비행기의 날개 주변 공기가 비행기를 받쳐 줘.", finish="stop"):
    response = http.return_value.getresponse.return_value
    response.status = 200
    response.read.return_value = json.dumps({
        "choices": [{"finish_reason": finish, "message": {"content": content}}],
    }).encode()


class WebCompanionTests(unittest.TestCase):
    def setUp(self):
        self.fake = FakeVoice()
        self.setup_app(COMPANION_VOICE_BACKEND=self.fake)

    def setup_app(self, **config):
        self.app = Flask(__name__)
        self.app.config.update(SECRET_KEY="synthetic-test-cookie", TESTING=True, **config)
        self.desk = DeskState()
        self.addCleanup(self.desk.close)
        register(self.app, self.desk)
        self.client = self.app.test_client()
        self.client.get("/api/companion/history")
        with self.client.session_transaction() as session:
            self.sid = session["desk"]

    def send(self, mode, request_id, text=None, *, client=None, generation=None, **fields):
        if generation is None:
            generation = self.desk.snapshot(self.sid)["generation"]
        if text is not None:
            fields["text"] = text
        return (client or self.client).post(f"/api/companion/{mode}", json=dict(
            fields, request_id=request_id, generation=generation,
        ))

    def history(self, client=None):
        return (client or self.client).get("/api/companion/history").json["messages"]

    @contextmanager
    def pending(self, mode, request_id, text=None, **fields):
        client = self.app.test_client()
        cookie = self.client.get_cookie("session")
        client.set_cookie(cookie.key, cookie.value)
        generation = self.desk.snapshot(self.sid)["generation"]
        responses = []
        thread = Thread(target=lambda: responses.append(self.send(
            mode, request_id, text, client=client, generation=generation, **fields,
        )), daemon=True)
        thread.start()
        try:
            yield responses
        finally:
            thread.join(3)
            self.assertFalse(thread.is_alive())

    def test_transcript_visible_before_reply_without_playback_ack(self):
        service = self.app.extensions["companion"]
        generation = self.desk.snapshot(self.sid)["generation"]
        self.fake.transcripts.append("안녕")
        entered = Event()

        def blocked(turn, *args, **kwargs):
            entered.set()
            deadline = monotonic() + 2
            while monotonic() < deadline:
                turn.token.check()
                sleep(.01)
            raise AssertionError("Cancellation did not reach the dialogue")

        with patch.object(service, "_reply", side_effect=blocked):
            with self.pending("voice", "early", display_first=True):
                self.assertTrue(entered.wait(2))
                self.assertEqual(service.voice_preview(self.sid, generation),
                                 {"request_id": "early", "transcript": "안녕"})
                self.assertIsNone(service.voice_preview(self.sid, generation + 1))
                self.assertIsNone(service.voice_preview("other", generation))
                self.assertEqual(self.send("displayed", "early").status_code, 409)
                self.assertFalse(service.active.displayed.is_set())
                self.assertEqual(self.send("cancel", "early").status_code, 200)
        self.assertIsNone(service.voice_preview(self.sid, generation))
        self.assertFalse(self.history())
        self.assertFalse(self.fake.played)

    def test_browser_voice_waits_for_its_display_ack_before_playback(self):
        synthesized = Event()
        original = self.fake.synthesize
        def synthesize(*args):
            original(*args)
            synthesized.set()
        self.fake.synthesize = synthesize
        service = self.app.extensions["companion"]
        generation = self.desk.snapshot(self.sid)["generation"]
        self.fake.transcripts.append("안녕")
        with self.pending("voice", "paint", display_first=True) as responses:
            self.assertTrue(synthesized.wait(2))
            preview = service.voice_preview(self.sid, generation)
            self.assertEqual(preview["transcript"], "안녕")
            self.assertTrue(preview["reply"])
            self.assertIsNone(service.voice_preview("another-session", generation))
            self.assertEqual(self.send("displayed", "wrong").status_code, 409)
            self.assertFalse(self.fake.played)
            self.assertEqual(self.send("displayed", "paint").status_code, 200)
        self.assertEqual(len(self.fake.played), 1)
        self.assertEqual(responses[0].json["reply"], preview["reply"])
        self.assertIsNone(service.voice_preview(self.sid, generation))

    def test_three_personas_keep_memory_and_explanation_in_both_modes(self):
        expressions = json.loads(files("pocket_pi").joinpath("config/expressions.json").read_text(encoding="utf-8"))
        for mode in ("text", "voice"):
            def ask(index, text):
                if mode == "voice":
                    self.fake.transcripts.append(text)
                response = self.send(mode, f"{mode}-{index}", text if mode == "text" else None)
                self.assertEqual(response.status_code, 200, response.json)
                return response.json["reply"]

            for character in ("chiikawa", "hachiware", "usagi"):
                with self.subTest(mode=mode, character=character):
                    self.desk.change(self.sid, {"character_id": character})
                    greeting = ask(1, "안녕")
                    choices = expressions["greeting"][character]["choices"]
                    self.assertIn(greeting, {text for text, *_ in choices if text})
                    ask(2, "내 별명은 종이별이야.")
                    ask(3, "아니, 내 별명은 종이별이 아니라 유리별이야.")
                    self.assertIn("유리별", ask(4, "아까 내 별명이 뭐였지?"))
                    history = self.history()
                    with patch("pocket_pi.voice.http.client.HTTPConnection") as http:
                        model_response(http, "야하!" if character == "usagi" else "좋아, 같이 이야기하자.")
                        ask(5, FOLLOW_UP)
                        payload = json.loads(http.return_value.request.call_args.args[2])
                        self.assertEqual(payload["messages"][1:-1], history)
                        self.assertEqual(payload.get("grammar"), USAGI_REPLY_GRAMMAR if character == "usagi" else None)
                        model_response(http)
                        self.assertIn("날개", ask(6, EXPLANATION))
                        self.assertNotIn("grammar", json.loads(http.return_value.request.call_args.args[2]))
                    self.assertEqual(len(self.history()), 8)
        self.assertEqual(len(self.fake.captures), 18)
        self.assertEqual(len(self.fake.spoken), 18)
        self.assertEqual(len(self.fake.played), 18)
        self.assertTrue(all(not path.parent.exists() for path in self.fake.captures + self.fake.played))

    def recall_food(self, request_id, *, client=None):
        with patch("pocket_pi.voice.http.client.HTTPConnection") as http:
            response = self.send("text", request_id, RECALL_FOOD, client=client)
            http.assert_not_called()
        self.assertEqual(response.status_code, 200, response.json)
        return response.json["reply"]

    def test_food_recall_outlives_four_turns_only_for_the_same_character_and_session(self):
        with patch("pocket_pi.voice.http.client.HTTPConnection") as http:
            model_response(http, "직접 만들었다니 멋지다!")
            self.assertEqual(self.send("text", "cook", MADE_FOOD).status_code, 200)
        for i in range(5):
            self.assertEqual(self.send("text", f"hi-{i}", "안녕!").status_code, 200)
        self.assertEqual(len(self.history()), 8)
        self.assertNotIn(MADE_FOOD, [entry["content"] for entry in self.history()])
        self.assertIn("김밥", self.recall_food("original"))

        other = self.app.test_client()
        self.assertEqual(self.history(other), [])
        self.assertNotIn("김밥", self.recall_food("other-session", client=other))
        self.desk.change(self.sid, {"character_id": "hachiware"})
        self.assertNotIn("김밥", self.recall_food("other-character"))
        self.desk.change(self.sid, {"character_id": "chiikawa"})
        self.assertIn("김밥", self.recall_food("back"))

    def test_food_correction_and_withdrawal_apply_across_text_and_voice(self):
        with patch("pocket_pi.voice.http.client.HTTPConnection") as http:
            model_response(http, "알겠어!")
            self.assertEqual(self.send("text", "cook", MADE_FOOD).status_code, 200)
            self.fake.transcripts.append("아니, 김밥이 아니라 주먹밥을 만들었어.")
            self.assertEqual(self.send("voice", "correct").status_code, 200)
            reply = self.recall_food("corrected")
            self.assertIn("주먹밥", reply)
            self.assertNotIn("김밥", reply)
            self.assertEqual(self.send("text", "forget-food", "내가 만든 음식은 잊어 줘.").status_code, 200)
            forgotten = self.recall_food("forgotten")
            self.assertNotIn("주먹밥", forgotten)
            self.assertNotIn("김밥", forgotten)

    def test_food_recall_ignores_assistant_claims_and_failed_or_cancelled_turns(self):
        with patch("pocket_pi.voice.http.client.HTTPConnection") as http:
            model_response(http, MADE_FOOD)
            self.assertEqual(self.send("text", "invent", FOLLOW_UP).json["reply"], MADE_FOOD)
            self.assertNotIn("김밥", self.recall_food("after-invention"))
            model_response(http, "맛있겠다!")
            self.fake.transcripts.extend([MADE_FOOD, MADE_FOOD])
            with patch("pocket_pi.dialogue.spoken_reply", side_effect=ProviderError("fixture")):
                self.assertEqual(self.send("voice", "failed").status_code, 502)
            self.assertNotIn("김밥", self.recall_food("after-failure"))

            # Cancel after the model has answered but before the turn is committed.
            synthesized = Event()
            with patch.object(self.fake, "synthesize", side_effect=lambda *args: synthesized.set()):
                with self.pending("voice", "cook", display_first=True) as responses:
                    self.assertTrue(synthesized.wait(2))
                    self.assertTrue(self.send("cancel", "cook").json["cancelled"])
            self.assertEqual(responses[0].status_code, 409)
            self.assertNotIn("김밥", self.recall_food("after-cancel"))

    def test_loopback_error_and_saved_openai_selection_have_no_external_fallback(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "provider.json").write_text(json.dumps({"provider": "openai", "model": "fixture"}))
            profile = root / "profile.json"
            profile.write_text(json.dumps({"text_chat": {"enabled": True, "provider": "openai",
                "endpoint": "http://127.0.0.1:18123/v1/chat/completions", "model": "local",
                "timeout": 0.2, "max_tokens": 70}}), encoding="utf-8")
            self.fake.transcripts.append(EXPLANATION)
            def read_saved(store, name, default):
                saved = root / name
                return json.loads(saved.read_text()) if saved.is_file() else default

            with (patch.object(ChatProviderStore, "_read", autospec=True, side_effect=read_saved) as store,
                  patch("pocket_pi.dialogue.OpenAIResponses") as external,
                  patch("pocket_pi.voice.http.client.HTTPConnection") as http):
                self.setup_app(POCKET_PROFILE=profile, COMPANION_VOICE_BACKEND=self.fake, STUDY_API_KEY="fixture")
                http.return_value.connect.side_effect = ConnectionRefusedError("private fixture detail")
                for mode in ("text", "voice"):
                    response = self.send(mode, mode, EXPLANATION if mode == "text" else None, provider="openai")
                    self.assertEqual(response.status_code, 502)
                    self.assertEqual(list(response.json), ["error"])
                    self.assertIn("로컬 모델", response.json["error"])
                self.assertEqual(http.call_count, 2)
                http.assert_called_with("127.0.0.1", 18123, timeout=0.2)
                external.assert_not_called()
                store.assert_not_called()
            self.assertEqual(self.history(), [])
            self.assertEqual(self.fake.spoken, [])
            self.assertEqual(self.desk.snapshot(self.sid)["activity"], "error")

    def test_unsafe_profile_endpoint_is_rejected_without_network_or_capture(self):
        with TemporaryDirectory() as directory:
            profile = Path(directory) / "profile.json"
            profile.write_text(json.dumps({"text_chat": {"enabled": True,
                "endpoint": "http://example.invalid/v1/chat/completions", "model": "local",
                "timeout": 10, "max_tokens": 70}}), encoding="utf-8")
            self.setup_app(POCKET_PROFILE=profile, COMPANION_VOICE_BACKEND=self.fake)
            with patch("pocket_pi.voice.http.client.HTTPConnection") as http:
                self.assertEqual(self.send("text", "text", EXPLANATION).status_code, 503)
                self.assertEqual(self.send("voice", "voice").status_code, 503)
                http.assert_not_called()
            self.assertEqual(self.fake.captures, [])

    def test_rejects_unvalidated_or_incomplete_usagi_reply_before_audio_or_memory(self):
        self.desk.change(self.sid, {"character_id": "usagi"})
        with patch("pocket_pi.voice.http.client.HTTPConnection") as http:
            model_response(http, "우나(좋아!)")
            self.assertEqual(self.send("text", "invalid", FOLLOW_UP).status_code, 502)
            for index, finish in enumerate(("stop", "length")):
                model_response(http, "우나(좋아!)" if finish == "stop" else "우나", finish=finish)
                self.fake.transcripts.append(FOLLOW_UP)
                response = self.send("voice", f"bad-{index}")
                self.assertEqual(response.status_code, 502)
                self.assertNotIn("reply", response.json)
        self.assertEqual(self.history(), [])
        self.assertEqual(self.fake.spoken, [])

    def test_device_facts_filter_stale_and_simulated_samples_for_text_and_voice(self):
        for index, (source, age, trusted) in enumerate((
            ("bh1750", 0, True), ("bh1750", 10, False), ("replay", 0, False), ("simulated", 0, False),
        )):
            with self.subTest(source=source, age=age), patch("pocket_pi.voice.http.client.HTTPConnection") as http:
                self.desk.set_observation_reader(lambda: {"light": (source, 23.4, monotonic() - age)})
                self.fake.transcripts.append(LIGHT)
                typed = self.send("text", f"t-{index}", LIGHT).json["reply"]
                voice = self.send("voice", f"v-{index}").json["reply"]
                self.assertEqual(voice, typed)
                self.assertEqual("23.4 lx" in typed, trusted)
                self.assertEqual(self.fake.spoken[-1], typed)
                http.assert_not_called()

    def test_duplicate_conflict_cancel_before_submit_and_session_isolation(self):
        self.fake.transcripts.append("안녕")
        first = self.send("voice", "one")
        repeated = self.send("voice", "one")
        self.assertEqual(first.json, repeated.json)
        self.assertEqual(self.send("text", "one", "안녕").status_code, 409)
        self.assertFalse(self.send("cancel", "one").json["cancelled"])
        self.assertEqual(len(self.fake.spoken), 1)
        self.assertEqual(len(self.history()), 2)
        self.assertTrue(self.send("cancel", "pre-empted").json["cancelled"])
        self.assertEqual(self.send("voice", "pre-empted").status_code, 409)
        self.assertEqual(len(self.fake.captures), 1)
        other = self.app.test_client()
        self.assertEqual(self.history(other), [])
        self.assertEqual(self.send("text", "one", "안녕", client=other).status_code, 200)
        self.assertEqual(len(self.history(other)), 2)

    def test_old_cookie_cannot_start_microphone_after_session_is_closed(self):
        generation = self.desk.snapshot(self.sid)["generation"]
        self.desk.end_session(self.sid)
        self.fake.transcripts.append("안녕")
        response = self.send("voice", "late-start", generation=generation)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.fake.captures, [])
        self.assertEqual(self.history(), [])

    def test_usagi_repeat_from_text_to_voice_uses_recent_expression_history(self):
        self.desk.change(self.sid, {"character_id": "usagi"})
        first = self.send("text", "greet-first", "안녕").json["reply"]
        self.fake.transcripts.append("안녕")
        second = self.send("voice", "greet-second").json["reply"]
        self.assertTrue(is_usagi_call(first), first)
        self.assertTrue(is_usagi_call(second), second)
        self.assertNotEqual(first, second)
        self.assertEqual(self.fake.spoken, [second])

    def test_cancelled_inflight_voice_can_neither_speak_nor_write_memory(self):
        entered, release = Event(), Event()

        def transcribe(path, token):
            entered.set()
            if not release.wait(2):
                raise VoiceError("timeout in fixture")
            token.check()
            return "안녕"

        with patch.object(self.fake, "transcribe", side_effect=transcribe):
            with self.pending("voice", "slow") as responses:
                try:
                    self.assertTrue(entered.wait(2))
                    self.assertEqual(self.desk.snapshot(self.sid)["activity"], "transcribing")
                    self.assertEqual(self.send("voice", "slow").status_code, 409)
                    self.assertTrue(self.send("cancel", "slow").json["cancelled"])
                    self.assertEqual(self.desk.snapshot(self.sid)["activity"], "idle")
                finally:
                    release.set()
        self.assertEqual(responses[0].status_code, 409)
        self.assertEqual(self.fake.spoken, [])
        self.assertEqual(self.history(), [])
        self.assertFalse(self.fake.captures[0].parent.exists())

    def test_cancelled_playback_releases_audio_lock_and_discards_turn(self):
        entered, release = Event(), Event()
        self.fake.transcripts.append("안녕")

        def play(path, token, on_started):
            on_started()
            entered.set()
            if not release.wait(2):
                raise VoiceError("timeout in fixture")
            token.check()

        with patch.object(self.fake, "play", side_effect=play):
            with self.pending("voice", "playing") as responses:
                try:
                    self.assertTrue(entered.wait(2))
                    self.assertTrue(self.desk.audio_lock.locked())
                    self.assertEqual(self.desk.snapshot(self.sid)["activity"], "speaking")
                    self.assertEqual(self.history(), [])
                    self.assertTrue(self.send("cancel", "playing").json["cancelled"])
                finally:
                    release.set()
        self.assertEqual(responses[0].status_code, 409)
        self.assertFalse(self.desk.audio_lock.locked())
        self.assertEqual(self.history(), [])
        self.assertFalse(self.fake.captures[0].parent.exists())

    def test_character_switch_and_session_close_discard_late_text(self):
        for operation in ("switch", "close"):
            entered, release = Event(), Event()

            def late_reply(text, token):
                entered.set()
                if not release.wait(2):
                    raise VoiceError("timeout in fixture")
                return "같이 이야기하자."

            with patch("pocket_pi.dialogue.LocalLLM") as model:
                model.return_value.reply.side_effect = late_reply
                with self.pending("text", "slow", FOLLOW_UP) as responses:
                    try:
                        self.assertTrue(entered.wait(2))
                        self.assertEqual(self.desk.snapshot(self.sid)["activity"], "thinking")
                        if operation == "switch":
                            self.desk.change(self.sid, {"character_id": "hachiware"})
                        else:
                            self.desk.end_session(self.sid)
                    finally:
                        release.set()
                self.assertEqual(responses[0].status_code, 409)
                self.assertNotIn("reply", responses[0].json)
                self.assertEqual(self.history(), [])
            if operation == "switch":
                self.desk.change(self.sid, {"character_id": "chiikawa"})
                self.assertEqual(self.history(), [])

    def test_output_warning_keeps_reply_and_records_stages_once(self):
        for failure in ("tts", "play"):
            self.fake.transcripts.append("안녕")
            self.fake.output_error = failure
            with patch.object(self.fake, "play", wraps=self.fake.play) as player:
                response = self.send("voice", failure)
                self.assertEqual(response.status_code, 200)
                result = response.json
                self.assertEqual(result["transcript"], "안녕")
                self.assertIn("글로", result["warning"])
                self.assertEqual(set(result["timings"]), {"recording", "asr", "dialogue", "tts", "total"}
                                 | ({"playback"} if failure == "play" else set()))
                self.assertTrue(all(value >= 0 for value in result["timings"].values()))
                self.assertEqual(player.call_count, int(failure == "play"))
                self.assertEqual(self.history()[-1], {"role": "assistant", "content": result["reply"]})
        self.assertEqual(len(self.fake.spoken), 2)
        self.assertEqual(len(self.history()), 4)

    def test_reaction_expires_without_clearing_a_newer_action(self):
        with patch("pocket_pi.web.companion.Timer") as timer:
            self.assertEqual(self.send("text", "greet", "안녕").status_code, 200)
            self.assertIsNotNone(self.desk.snapshot(self.sid)["emotion"])
            _, expire, args = timer.call_args.args
            expire(*args)
            self.assertIsNone(self.desk.snapshot(self.sid)["emotion"])

            self.assertEqual(self.send("text", "greet-again", "안녕").status_code, 200)
            _, expire, args = timer.call_args.args
            state = self.desk.snapshot(self.sid)
            self.desk.apply(self.sid, state["generation"], emotion="curious", actionId=state["actionId"] + 1)
            expire(*args)
            self.assertEqual(self.desk.snapshot(self.sid)["emotion"], "curious")

    def test_profile_builds_existing_c920_whisper_piper_and_alsa_arguments(self):
        with TemporaryDirectory() as directory:
            profile = Path(directory) / "voice.json"
            profile.write_text(json.dumps({"voice": {"enabled": True,
                "whisper_executable": "whisper-cli", "whisper_model": "turbo-q5.bin",
                "whisper_vad_model": "silero.bin", "tts_voice": "kss-medium.onnx",
                "tts_command": ["piper-wrapper", "{text_file}", "{output_wav}", "{voice}"],
                "llm_endpoint": "http://127.0.0.1:18080/v1/chat/completions"},
                "audio": {"capture_device": "plughw:CARD=C920,DEV=0", "record_seconds": 6,
                          "playback_device": "auto-hdmi"}}), encoding="utf-8")
            commands = []
            stage_at_play = []

            def run(argv, token, timeout, watched_files=(), *, on_started=None):
                commands.append(argv)
                if on_started:
                    on_started()
                if argv[0] == "arecord":
                    write_wav(Path(argv[-1]))
                elif argv[0] == "whisper-cli":
                    Path(argv[argv.index("-of") + 1]).with_suffix(".txt").write_text("안녕", encoding="utf-8")
                elif argv[0] == "piper-wrapper":
                    write_wav(Path(argv[2]), rate=22050)
                elif argv[0] == "aplay":
                    stage_at_play.append(self.desk.snapshot(self.sid)["activity"])
                    self.assertTrue(self.desk.audio_lock.locked())
                    with wave.open(argv[-1], "rb") as stream:
                        self.assertEqual(stream.getframerate(), 22050)
                        self.assertEqual(int.from_bytes(stream.readframes(1), "little"), int(8192 * .60))

            with (patch("pocket_pi.web.companion_voice.CommandRunner.run", side_effect=run),
                  patch("pocket_pi.web.companion_voice.playback_device", return_value="default:CARD=vc4hdmi0") as output):
                self.setup_app(POCKET_PROFILE=profile)
                self.assertEqual(commands, [])
                response = self.send("voice", "voice")
                self.assertEqual(response.status_code, 200, response.json)
                output.assert_called_once_with("auto-hdmi")
            self.assertEqual([argv[0] for argv in commands], ["arecord", "whisper-cli", "piper-wrapper", "aplay"])
            self.assertEqual(commands[0][1:-1], ["-q", "-D", "plughw:CARD=C920,DEV=0", "-t", "wav", "-f",
                                                "S16_LE", "-r", "16000", "-c", "1", "-d", "6"])
            for args in (["-m", "turbo-q5.bin"], ["-l", "ko"], ["-vm", "silero.bin"], ["-vp", "700"], ["-bs", "2"]):
                offset = commands[1].index(args[0])
                self.assertEqual(commands[1][offset:offset + 2], args)
            self.assertEqual(commands[2][-1], "kss-medium.onnx")
            self.assertEqual(stage_at_play, ["speaking"])
            self.assertFalse(Path(commands[0][-1]).parent.exists())
            self.assertFalse(self.desk.audio_lock.locked())


if __name__ == "__main__":
    unittest.main()
