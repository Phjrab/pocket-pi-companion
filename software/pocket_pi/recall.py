"""Small, session-only index of unambiguous Korean user declarations.

Keep the latest object for each event. No assistant text, model context injection,
cross-character lookups or disk persistence. Only direct questions read it.
"""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Event:
    key: str
    value: str | None


# An anchored sentence deliberately rejects reported speech, questions,
# negation and third-party subjects. Bound both the prefix and the noun.
_PREFIX = (
    r'(?:(?:아니(?:야)?|정정할게)[,.! ]+)?'
    r'(?:(?:내가|나는|난|나|제가|저는|전|오늘|어제|아까|방금|처음으로|처음|혼자|직접|'
    r'아침에|점심에|저녁에|아침으로|점심으로|저녁으로|간식으로|친구한테|친구에게|친구한테서) ){0,7}'
)
_NOUN = r'[가-힣A-Za-z0-9]{1,24}'
_OBJECT = (r'(?:' + _NOUN + r'(?:이|가)? (?:아니라|아니고|말고) )?'
           r'(?P<value>' + _NOUN + r'?)(?:[을를] *| )')
_VERBS = {'만든': '만들었|만들어 봤|요리했', '먹은': '먹었', '받은': '받았|선물 받았|선물받았',
          '산': '샀|사 왔|사왔', '좋아하는': '좋아해'}
_STATEMENTS = [
    (key, re.compile(_PREFIX + _OBJECT + '(?:' + verb + ')' +
                     (r'요?' if key == '좋아하는' else r'어(?:요)?') +
                     r'(?:[.! ]+기억해 (?:줘|주세요))?[.!…]*'))
    for key, verb in _VERBS.items()
]
_REJECT = frozenset(
    '뭘 무엇 뭐 어떤 누구 그것 이것 저것 그걸 거 걸 것 나 너 안 못 직접 혼자 다시 친구가 친구는 내가 나는 '
    '나도 아직 오늘 어제 처음 방금 아까 저 난 저희 우리 누가 그가 어제는 오늘은 처음으로 정말 잘'.split()
)
_TOPIC = (r'(?:(?:아까|오늘|어제|전에|방금|내가|제가|나는|난|내|처음으로|혼자|직접|친구한테|친구에게) ){0,6}'
          r'(?P<key>' + '|'.join(_VERBS) + r') *(?:음식|요리|메뉴|간식|물건|선물|거|것|게|건)'
          r'(?:이|가|은|는|을|를)? *')
_ASK = re.compile(_TOPIC + r'(?:(?:뭐|무엇)(?:야|예요|이야|지|였지|였어|였더라|였나요|이었지|이었어|이었더라)'
                  r'|기억(?:해|나)|(?:다시 )?(?:알려|말해) *(?:줘|주세요|줄래))[.!?…]*')
_FORGET = re.compile(_TOPIC + r'(?:잊어|지워) *(?:줘|주세요)[.!…]*')
_VERBAL_ASK = re.compile(
    r'(?:(?:아까|방금|나|내가|제가|나는|오늘|어제|그때) ){1,5}(?:뭘|뭐|무엇을) '
    r'(?P<verb>만들었|먹었|받았|샀|좋아한다고 했)(?:지|더라|어|다고 했지|다고 했더라)[?!.…]*'
)
_VERBAL_KEYS = {'만들었':'만든', '먹었':'먹은', '받았':'받은', '샀':'산', '좋아한다고 했':'좋아하는'}


def _clean(text):
    return ' '.join(text.split()) if len(text) <= 180 else ''


def event_update(text):
    text = _clean(text)
    forgotten = _FORGET.fullmatch(text)
    if forgotten:
        return Event(forgotten['key'], None)
    for key, pattern in _STATEMENTS:
        match = pattern.fullmatch(text)
        if not match:
            continue
        value = match['value']
        if value not in _REJECT and not value.endswith(('한테', '에게', '께서')):
            return Event(key, value)
    return None


def event_query(text):
    text = _clean(text)
    match = _ASK.fullmatch(text)
    if match:
        return match['key']
    match = _VERBAL_ASK.fullmatch(text)
    return _VERBAL_KEYS[match['verb']] if match else None


def event_reply(text, events):
    key = event_query(text)
    if key is None:
        return None
    value = events.get(key)
    if value is None:
        return '이번 대화에선 아직 잘 모르겠어요. 다시 알려 줄래요?'
    particle = '이라고' if '가' <= value[-1] <= '힣' and (ord(value[-1]) - ord('가')) % 28 else '라고'
    return f'{key} 건 ‘{value}’{particle} 했어요.'
