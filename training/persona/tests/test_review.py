import re
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import review


BASE_URL = "http://127.0.0.1:5055"


def item(item_id, character, category):
    return {
        "id": item_id,
        "character": character,
        "category": category,
        "user": "오늘 어땠어?",
        "observation": "기온 22 °C" if category == "sensor" else "",
        "history": [{"role": "user", "content": "잊지 말아 줘!"}],
        "system": "테스트용 시스템 프롬프트 <script>alert(1)</script>",
        "candidates": ["응…", "와아!", "그랬구나."],
        "scenario": "observed" if category == "sensor" else "none",
        "situation_id": f"{category}-001",
    }


class ReviewTest(unittest.TestCase):
    def setUp(self):
        self.work = Path(self.enterContext(TemporaryDirectory()))
        self.items = [item("first", "chiikawa", "greeting"), item("second", "hachiware", "sensor")]
        self.decisions = {}
        self.enterContext(patch.object(review, "settings", return_value={
            "target_per_character": {"chiikawa": 400, "hachiware": 400, "usagi": 250},
            "k": 3,
            "max_chars": 96,
            "category_min": {"chiikawa": 30, "hachiware": 30, "usagi": 20},
        }))
        self.enterContext(patch.object(review, "load_review", side_effect=self.load_review))
        self.save = self.enterContext(patch.object(review, "save_decision", side_effect=self.save_decision))
        self.client = review.create_app(self.work).test_client()

    def load_review(self, work):
        self.assertEqual(work, self.work)
        return self.items, self.decisions.copy()

    def save_decision(self, work, item_id, answer):
        self.assertEqual(work, self.work)
        self.decisions[item_id] = answer

    def page(self):
        response = self.client.get("/", base_url=BASE_URL)
        self.assertEqual(response.status_code, 200)
        return response.get_data(as_text=True)

    def form(self, choice, **values):
        page = self.page()
        return {
            "item_id": re.search(r'name="item_id" value="([^"]+)"', page)[1],
            "token": re.search(r'name="token" value="([^"]+)"', page)[1],
            "choice": choice,
            **values,
        }

    def post(self, form, **kwargs):
        return self.client.post("/", base_url=BASE_URL, data=form, **kwargs)

    def test_loads_context_then_saves_choice_and_advances(self):
        first = self.page()
        self.assertIn("관측 정보 없음", first)
        self.assertIn("잊지 말아 줘!", first)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", first)
        response = self.post(self.form("2"), headers={"Origin": BASE_URL}, follow_redirects=True)
        self.save.assert_called_once_with(self.work, "first", "와아!")
        self.assertEqual(response.history[0].status_code, 303)
        second = response.get_data(as_text=True)
        self.assertIn("기온 22 °C", second)
        self.assertIn('name="item_id" value="second"', second)
        self.assertIn("채택 1 · 거절 0", second)
        self.assertIn("치이카와 채택 1 / 400", second)
        self.assertRegex(second, r"<th scope=\"row\">일상 인사</th>\s*<td>1</td>\s*<td>0</td>")

    def test_resume_edit_and_reject_with_fresh_app_instances(self):
        self.assertEqual(self.post(self.form("edit", edited="  처음 듣는 얘기야! ")).status_code, 303)
        self.client = review.create_app(self.work).test_client()
        self.assertEqual(self.form("reject")["item_id"], "second")
        self.assertEqual(self.post(self.form("reject")).status_code, 303)
        self.client = review.create_app(self.work).test_client()
        page = self.page()
        self.assertIn("대기 중인 검수가 없습니다", page)
        self.assertIn("채택 1 · 거절 1", page)
        self.assertEqual(self.decisions, {"first": "처음 듣는 얘기야!", "second": None})

    def test_invalid_edit_stays_open_and_keeps_draft(self):
        self.save.side_effect = ValueError("길이 상한을 넘었습니다.")
        response = self.post(self.form("edit", edited="수정 중인 답변 <3"))
        page = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 400)
        self.assertIn('id="editor" open', page)
        self.assertIn("수정 중인 답변 &lt;3", page)
        self.assertIn("길이 상한을 넘었습니다.", page)
        self.assertEqual(self.decisions, {})

    def test_stale_tabs_and_changed_candidates_cannot_save(self):
        form = self.form("1")
        self.items[0]["candidates"][0] = "새 후보"
        self.assertEqual(self.post(form).status_code, 409)
        self.save.assert_not_called()
        form = self.form("1")
        self.assertEqual(self.post(form).status_code, 303)
        self.assertEqual(self.post(form).status_code, 409)
        self.save.assert_called_once_with(self.work, "first", "새 후보")

    def test_browser_form_preserves_local_origin(self):
        page = self.client.get("/", base_url=BASE_URL)
        self.assertEqual(page.headers["Referrer-Policy"], "same-origin")
        form = self.form("1")
        headers = {"Sec-Fetch-Site": "same-origin", "Origin": "null"}
        self.assertEqual(self.post(form, headers=headers).status_code, 403)
        self.save.assert_not_called()
        headers["Origin"] = BASE_URL
        self.assertEqual(self.post(form, headers=headers).status_code, 303)
        self.save.assert_called_once_with(self.work, "first", "응…")

    def test_rejects_untrusted_requests_and_tokens(self):
        form = self.form("1")
        self.assertEqual(self.client.get("/").status_code, 403)
        remote = self.client.get("/", base_url=BASE_URL, environ_overrides={"REMOTE_ADDR": "192.0.2.1"})
        self.assertEqual(remote.status_code, 403)
        self.assertEqual(self.post(form, headers={"Origin": "http://127.0.0.1:9999"}).status_code, 403)
        self.assertEqual(self.post(form, headers={"Sec-Fetch-Site": "cross-site"}).status_code, 403)
        self.assertEqual(self.post({**form, "token": "유효하지 않음"}).status_code, 409)
        self.save.assert_not_called()

    def test_usagi_target_and_call_hints(self):
        self.items[:] = [dict(item("third", "usagi", "joy"), candidates=["우나", "우라라!", "우나?"])]
        page = self.page()
        self.assertIn("우사기 채택 0 / 250", page)
        self.assertIn("우라라", page)
        self.assertIn("curious", page)
        self.assertIn("최대 16자", page)

    def test_empty_queue_explains_how_to_continue(self):
        self.items.clear()
        page = self.page()
        self.assertIn("검수할 후보가 없습니다", page)
        self.assertIn("check_batch.py", page)
        self.assertNotIn('id="review-form"', page)

    def test_inconsistent_queue_reports_storage_error(self):
        with patch.object(review, "load_review", side_effect=ValueError("파일 내용이 바뀌었습니다.")):
            response = self.client.get("/", base_url=BASE_URL)
        self.assertEqual(response.status_code, 409)
        self.assertIn("파일 내용이 바뀌었습니다.", response.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
