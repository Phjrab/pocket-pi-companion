import unittest
from unittest.mock import patch

from pocket_pi import dialogue
from pocket_pi.memory import ConversationMemory
from pocket_pi.recall import event_query, event_reply, event_update
from pocket_pi.voice import CancelToken


class EventRecallTests(unittest.TestCase):
    def test_independent_facts_outlive_the_recent_prompt(self):
        memory = ConversationMemory()
        pairs = [
            ('나 오늘 김밥 만들었어!', '아까 내가 만든 음식이 뭐였지?', '김밥'),
            ('오늘 점심으로 쌀국수를 먹었어.', '내가 아까 뭐 먹었더라?', '쌀국수'),
            ('난 딸기를 좋아해.', '내가 좋아하는 게 뭐야?', '딸기'),
            ('친구한테 그림엽서를 선물 받았어.', '내가 받은 선물이 뭐였더라?', '그림엽서'),
            ('어제 연필을 샀어.', '아까 내가 산 물건이 뭐야?', '연필'),
        ]
        for message, _, _ in pairs:
            memory.remember(message, '나도 빵을 만들었어!')
        for _ in range(8):
            memory.remember('안녕!', '안녕.')
        self.assertEqual(len(memory.snapshot()), 8)
        for _, q, value in pairs:
            with self.subTest(q=q):
                self.assertIn(value, event_reply(q, memory.events()))
        previous = memory.events()
        memory.clear()
        self.assertFalse(memory.events())
        self.assertEqual(len(previous), 5)

    def test_not_evidence(self):
        for text in ('친구가 김밥을 만들었어.', '아빠는 파이를 만들었어.', '김밥을 만들었어?',
                     '친구가 “김밥을 만들었어”라고 했어.', '김밥을 안 만들었어.',
                     '김밥을 만들지 않았어.', '나는 못 만들었어.', '뭘 만들었어',
                     '좋아하는 음식이 뭐야?', '나는 김밥을 만들었으면 좋겠어.', '오늘 처음으로 혼자 만들었어.'):
            self.assertIsNone(event_update(text), text)
        self.assertIsNone(event_query('친구가 만든 음식이 뭐였지?'))
        self.assertIsNone(event_query('내가 만든 요리 사진을 보여 줄래?'))

    def test_forget_does_not_send_old_values_to_model(self):
        m = ConversationMemory()
        m.remember('김밥을 만들었어.', '김밥이구나!')
        m.remember('딸기를 먹었어.', '맛있겠다.')
        m.remember('내가 만든 음식은 잊어 줘.', '알겠어요.')
        self.assertEqual(m.events(), {'먹은': '딸기'})
        with patch('pocket_pi.dialogue.LocalLLM') as model:
            model.return_value.reply.return_value = '무엇이든 좋아!'
            dialogue.reply('우리 같이 이야기하자.', CancelToken(), 'chiikawa', m.snapshot(),
                           'prompt', dict(provider='local', endpoint='unused', events=m.events()))
            self.assertNotIn('김밥', str(model.call_args.kwargs['history']))
