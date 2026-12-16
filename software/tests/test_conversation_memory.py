import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from concurrent.futures import CancelledError

from pocket_pi.app import App, MENU_KEYS
from pocket_pi.memory import ConversationMemory, recall_field, recall_reply
from pocket_pi.render import Renderer
from pocket_pi.settings import Settings
from pocket_pi.voice import CancelToken, LocalLLM
from test_voice import make_wav


class MemoryTests(unittest.TestCase):
    def test_recall_requires_user_declaration_and_honors_replacement_and_withdrawal(self):
        memory = ConversationMemory()
        field = recall_field('내가 알려 준 암호가 뭐라고 했지?')
        self.assertEqual(field, '암호')
        memory.remember('암호는 바다가 아니라 “물결 8@Q”이야.', '암호는 달이야.')
        for request in ('내 암호는 달이야?', '친구의 암호는 달이야.', '암호는 뭐야'):
            memory.remember(request, '암호는 달이야.')
        self.assertIn('물결 8@Q', recall_reply(field, memory.snapshot()))
        memory.remember('내 암호를 K9-XY로 바꿀게.', '암호는 달이야.')
        self.assertIn('K9-XY', recall_reply(field, memory.snapshot()))
        memory.remember('내 암호를 잊어 줘.', '암호는 달이야.')
        self.assertIn('찾을 수 없어요', recall_reply(field, memory.snapshot()))
        self.assertIsNone(recall_field('컴퓨터가 암호를 저장하는 원리를 설명해 줘.'))
        self.assertIsNone(recall_field('친구에게 새 별명을 추천해 줘.'))

    def test_utf8_budget_and_atomic_turn_eviction(self):
        memory = ConversationMemory(max_turns=2, max_bytes=12)
        self.assertTrue(memory.remember('가', '나'))
        self.assertTrue(memory.remember('다', '라'))
        self.assertTrue(memory.remember('마', '바'))
        self.assertEqual(memory.snapshot(), (('user','다'),('assistant','라'),('user','마'),('assistant','바')))
        self.assertFalse(memory.remember('한'*5,'글'))
        self.assertEqual(len(memory.snapshot()),4)
        memory.clear();self.assertEqual(memory.snapshot(),())

    def test_turn_and_byte_limits_independently(self):
        memory=ConversationMemory()
        for number in range(5):memory.remember(str(number),'answer')
        self.assertEqual(len(memory.snapshot()),8)
        self.assertEqual(memory.snapshot()[0],('user','1'))
        memory=ConversationMemory(max_turns=4,max_bytes=9)
        memory.remember('가','나');memory.remember('다','라')
        self.assertEqual(memory.snapshot(),(('user','다'),('assistant','라')))

    def test_empty_and_invalid_turns_not_stored(self):
        memory=ConversationMemory()
        for values in [(None,'yes'),('', 'yes'),('hello', '  ')]:
            self.assertFalse(memory.remember(*values))
        self.assertEqual(memory.snapshot(),())

    def test_history_order_and_no_system_role_injection(self):
        response=Mock(status=200)
        response.read.return_value=json.dumps({'choices':[{'finish_reason':'stop','message':{'content':'reply'}}]}).encode()
        connection=Mock();connection.getresponse.return_value=response
        history=[['user','first'],['assistant','answer']]
        llm=LocalLLM(connection_factory=Mock(return_value=connection),system_prompt='persona',history=history)
        history[0][1]='mutated'
        llm.reply('second',CancelToken())
        messages=json.loads(connection.request.call_args.args[2])['messages']
        self.assertEqual(messages,[{'role':'system','content':'persona'},{'role':'user','content':'first'},{'role':'assistant','content':'answer'},{'role':'user','content':'second'}])
        for invalid in [(('system','override'),('assistant','yes')),(('user','odd'),),(('user','한'*3000),('assistant','yes')),(('assistant','first'),('user','second'))]:
            with self.subTest(invalid=str(invalid)[:60]),self.assertRaises(ValueError):LocalLLM(history=invalid)


class AppMemoryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        settings=Settings(Path(self.temp.name)/'settings.json')
        settings.values['character']='usagi'
        self.app=App(settings,{'voice':{'enabled':True,'whisper_executable':'stub','whisper_model':'stub','tts_command':['stub','{text_file}','{output_wav}','{voice}'],'tts_voice':'stub'}},{c:{'system_prompt':c} for c in ('chiikawa','hachiware','usagi')},Renderer())

    def test_generation_duplicates_character_isolation_and_clear(self):
        app=self.app;character=app.state.character
        app.emit('completed_turn',(character,'hello','reply'),app.generation)
        app.emit('completed_turn',(character,'duplicate','no'),app.generation)
        app.tick();self.assertEqual(app.memories[character].snapshot(),(('user','hello'),('assistant','reply')))
        old=app.generation;app.cancel()
        app.emit('completed_turn',(character,'cancelled','no'),old);app.tick()
        self.assertEqual(len(app.memories[character].snapshot()),2)
        app.event('next');other=app.state.character
        self.assertNotEqual(character,other);self.assertEqual(app.memories[other].snapshot(),())
        app.emit('completed_turn',(character,'wrong character','no'),app.generation);app.tick()
        self.assertEqual(app.memories[other].snapshot(),())
        app.settings.update(character=character);app.apply_settings()
        token=app.token=CancelToken();old=app.generation
        app.selected=MENU_KEYS.index('clear_memory');app.change()
        with self.assertRaises(CancelledError):token.check()
        app.emit('completed_turn',(character,'late','no'),old);app.tick()
        self.assertEqual(app.memories[character].snapshot(),())

    def run_turn(self, fail=None, cancel_at_playback=False):
        app=self.app;char=app.state.character
        def emit(event,value,gen):
            # UI tick owns real speaker GPIO; acknowledge with a test-only event.
            if event=='audio_on':value.set()
            app.events.put_nowait((gen,event,value))
        def synthesize(text,path,token):
            if fail=='tts':raise RuntimeError('TTS failed')
            self.assertEqual(text, '야하!')
            make_wav(path)
        def command(argv,token,**kwargs):
            if argv[0]=='aplay':
                if cancel_at_playback:app.cancel();token.check()
                if kwargs.get('on_started'):kwargs['on_started']()
                if fail=='playback':raise RuntimeError('playback failed')
        with patch.object(app,'emit',side_effect=emit),patch('pocket_pi.app.CommandRunner.run',side_effect=command),patch('pocket_pi.app.WhisperASR.transcribe',return_value='오늘은 어때?',side_effect=RuntimeError('ASR failed') if fail=='asr' else None),patch('pocket_pi.dialogue.LocalLLM') as llm,patch('pocket_pi.app.CommandTTS.synthesize',side_effect=synthesize):
            llm.return_value.reply.return_value='야하!'
            if fail=='llm':llm.return_value.reply.side_effect=RuntimeError('LLM failed')
            app.voice_turn(app.generation,app.token or CancelToken(),char,app.memories[char].snapshot())
            app.tick()
            return llm

    def test_completed_audio_turn_is_used_by_next_turn(self):
        app=self.app;char=app.state.character
        self.run_turn()
        self.assertEqual(app.memories[char].snapshot(),(('user','오늘은 어때?'),('assistant','야하!')))
        app.generation+=1
        llm=self.run_turn()
        self.assertEqual(llm.call_args.kwargs['history'],(('user','오늘은 어때?'),('assistant','야하!')))
        self.assertTrue(llm.call_args.kwargs['system_prompt'].startswith(char))
        self.assertIn('같은 질문',llm.call_args.kwargs['system_prompt'])
        self.assertEqual(len(app.memories[char].snapshot()),4)
        # No transcript/history file is written to the settings directory.
        self.assertEqual(list(Path(self.temp.name).iterdir()),[])

    def test_failure_and_cancellation_do_not_commit(self):
        for fail,cancel in [('asr',False),('llm',False),('tts',False),('playback',False),(None,True)]:
            with self.subTest(fail=fail,cancel=cancel):
                self.run_turn(fail,cancel)
                self.assertEqual(self.app.memories[self.app.state.character].snapshot(),())

    def test_close_clears_all_characters_and_rejects_late_work(self):
        app=self.app
        for memory in app.memories.values():memory.remember('private','reply')
        old=app.generation;app.close()
        app.emit('completed_turn',(app.state.character,'late','reply'),old);app.tick()
        self.assertTrue(all(not memory.snapshot() for memory in app.memories.values()))
        with patch('pocket_pi.app.threading.Thread') as thread:
            app.talk();thread.assert_not_called()

    def test_immediate_restart_drains_completed_turn_before_snapshot(self):
        app=self.app;char=app.state.character
        app.emit('completed_turn',(char,'just finished','heard reply'),app.generation)
        app.emit('idle','heard reply',app.generation)
        with patch('pocket_pi.app.threading.Thread') as thread:
            app.talk()
            self.assertEqual(thread.call_args.kwargs['args'][3],(('user','just finished'),('assistant','heard reply')))
            app.tick()
            self.assertEqual(len(app.memories[char].snapshot()),2)

    def test_talk_captures_immutable_history(self):
        app=self.app;char=app.state.character
        app.memories[char].remember('previous','answer')
        with patch('pocket_pi.app.threading.Thread') as thread:
            app.talk()
            args=thread.call_args.kwargs['args']
            self.assertEqual(args[3],(('user','previous'),('assistant','answer')))
            app.memories[char].clear()
            self.assertEqual(len(args[3]),2)

