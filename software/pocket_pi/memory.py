"""Bounded, volatile conversation turns. No disk, network, or sensor access."""
from collections import deque
from dataclasses import dataclass
import re

from .recall import event_update


DEFAULT_RECENT_REPLIES = 5
MAX_RECENT_REPLIES = 20


# Only a complete, first-person conversational declaration is evidence. Quoting
# the value supports spaces and punctuation without interpreting their contents.
_SCOPE = r'(?:(?:이|이번|우리)\s*대화(?:의|에서)?\s*|내\s+|제\s+|나의\s+|우리\s+)*'
_FIELD = r'(?P<field>암호|별명)'
_VALUE = r'''(?:"[^"\r\n]{1,64}"|'[^'\r\n]{1,64}'|“[^”\r\n]{1,64}”|‘[^’\r\n]{1,64}’|[\w@#+!.-]{1,64}?)'''
_CORRECTION = r'(?:(?:아니|아니야|정정할게|정정할게요|정정)[,.!:\s]+)*'
_DECLARATION = re.compile(
    _CORRECTION + _SCOPE + r'(?:새(?:로운)?\s+)?' + _FIELD +
    r'(?:(?:는|은)\s*(?:' + _VALUE + r'(?:이|가)?\s*(?:아니라|아니고|말고)\s*)?'
    r'(?P<value>' + _VALUE + r')(?P<ending>이야|야|이에요|예요|입니다)|'
    r'(?:를|을)\s*(?P<changed>' + _VALUE + r')(?:으)?로\s*(?:바꿀게요?|바꿨어요?|정정할게요?|정했어요?|정할게요?))'
    r'[.!\s]*(?:(?:(?:꼭|잘)\s*)?기억해\s*(?:줘|줘요|주세요|둬)[.!\s]*)?'
)
_WITHDRAWAL = re.compile(
    _CORRECTION + _SCOPE + _FIELD + r'(?:[은는을를이가])?\s*(?:잊어\s*줘|지워\s*줘|취소할게|'
    r'(?:아직\s*)?(?:안\s*정했어|정하지\s*않았어|정한\s*적\s*없어|없어)요?)[.!\s]*'
)
_DENIAL = re.compile(_CORRECTION + _SCOPE + _FIELD + r'(?:은|는)\s*' + r'(?P<value>' + _VALUE +
                     r')(?:이|가)?\s*아니(?:야|에요|예요)[.!\s]*')
_CALL_ME = re.compile(r'(?:앞으로\s*)?(?:나를|날|저를)\s+(?P<value>' + _VALUE +
                      r')(?:이?라고|이?라|으?로)\s*불러\s*(?:줘|주세요|줘요)[.!\s]*')
_RECALL = re.compile(
    r'(?:(?:날|나를|저를)\s+(?=(?:내\s+)?별명으로))?'
    r'(?:(?:내가|제가|내|제|우리|이\s*대화(?:의|에서)?|이번\s*대화(?:의|에서)?|아까|전에|방금|앞에서|'
    r'말한|정한|알려\s*준|입력한)\s*)*' + _FIELD + r'(?:[이가은는을를])?\s*'
    r'(?:(?:뭐|무엇)(?:야|예요|였지|였더라|였어|였나요|였죠|지|라고\s*(?:했지|했어))|기억(?:나|해)|'
    r'(?:(?:한\s*번만|다시|한번\s*더)\s*)?(?:말해|알려)\s*(?:줘|주세요|줄래)|'
    r'으로\s*(?:(?:나를|날)\s*)?불러\s*(?:줘|주세요|줄래)(?:[.!]\s*아직\s*안\s*알려\s*줬으면\s*먼저\s*물어봐)?)'
    r'[.!?…\s]*'
)


def recall_field(request):
    match = _RECALL.fullmatch(request.strip())
    return match['field'] if match else None


@dataclass(frozen=True)
class MemoryUpdate:
    field: str
    value: str | None
    denied: bool = False


def memory_update(message):
    """Recognize a complete user declaration, denial, or withdrawal."""
    message = message.strip()
    withdrawal = _WITHDRAWAL.fullmatch(message)
    if withdrawal:
        return MemoryUpdate(withdrawal['field'], None)
    match = _DECLARATION.fullmatch(message)
    denied = False
    if match:
        field = match['field']
        value = match['value'] or match['changed']
        ending = match['ending']
    else:
        match = _DENIAL.fullmatch(message)
        denied = match is not None
        match = match or _CALL_ME.fullmatch(message)
        if not match:
            return None
        field = match['field'] if denied else '별명'
        value, ending = match['value'], None
        if not denied and value in ('별명', '이름', '애칭'):
            return None
    if value[0] in "\"'“‘":
        value = value[1:-1]
    elif value in ('뭐', '무엇', '어디', '누구', '얼마', '언제', '몇', '뭔', '어떤', '아니'):
        return None
    elif (ending == '이야' and '가' <= value[-1] <= '힣'
          and (ord(value[-1]) - ord('가')) % 28 == 0):
        # A vowel-final noun ending in 이 takes 야 (e.g. 오이 + 야).
        value += '이'
    return MemoryUpdate(field, value, denied) if value.strip() else None


def recall_reply(field, history):
    """Resolve two opt-in fields on demand from the caller's bounded, paired snapshot."""
    excluded = set()
    for role, message in reversed(history):
        if role != 'user':
            continue
        update = memory_update(message)
        if not update or update.field != field:
            continue
        if update.denied:
            excluded.add(update.value)
            continue
        if update.value is None or update.value in excluded:
            break
        return (f'반가워요, {update.value}!' if field == '별명' else f'알려 준 암호는 ‘{update.value}’예요.')
    return ('어떤 별명으로 부를까요?' if field == '별명'
            else '최근 대화에서 알려 준 암호를 찾을 수 없어요.')


def validated_history(history):
    """Freeze bounded complete pairs before either provider builds its payload."""
    entries = tuple(history)
    if len(entries) > 8 or len(entries) % 2:
        raise ValueError('History must contain at most four complete turns')
    result = []
    size = 0
    for index, entry in enumerate(entries):
        if not isinstance(entry, (tuple, list)) or len(entry) != 2:
            raise ValueError('Invalid conversation history')
        role, text = entry
        if (role != ('user' if index % 2 == 0 else 'assistant')
                or not isinstance(text, str) or not text.strip()):
            raise ValueError('Invalid conversation history')
        size += len(text.encode('utf-8'))
        result.append((role, text))
    if size > 8192:
        raise ValueError('Conversation history exceeded limit')
    return tuple(result)


class ConversationMemory:
    """Main-thread-owned history; a turn is an atomic user/assistant pair."""
    def __init__(self, max_turns=4, max_bytes=8192):
        if not 1 <= max_turns <= 4 or not 1 <= max_bytes <= 8192:
            raise ValueError('Invalid conversation memory bounds')
        self.max_turns, self.max_bytes = max_turns, max_bytes
        self._turns = deque()
        self._events = {}
        self._bytes = 0
        self._recent = deque()
        self._recent_bytes = 0

    def remember(self, user, assistant):
        if not all(isinstance(text, str) and text.strip() for text in (user, assistant)):
            return False
        size = len(user.encode('utf-8')) + len(assistant.encode('utf-8'))
        if size > self.max_bytes:
            return False  # Never truncate Korean or leave half of a turn.
        event = event_update(user)
        if event:
            if event.value is None:
                self._events.pop(event.key, None)
            else:
                self._events[event.key] = event.value
        self._turns.append((user, assistant, size)); self._bytes += size
        while len(self._turns) > self.max_turns or self._bytes > self.max_bytes:
            self._bytes -= self._turns.popleft()[2]
        reply_bytes = len(assistant.encode('utf-8'))
        self._recent.append((assistant, reply_bytes))
        self._recent_bytes += reply_bytes
        while len(self._recent) > MAX_RECENT_REPLIES or self._recent_bytes > self.max_bytes:
            self._recent_bytes -= self._recent.popleft()[1]
        return True

    def events(self):
        """Return a detached snapshot for the in-flight turn."""
        return self._events.copy()

    def snapshot(self):
        return tuple((role, text) for user, assistant, _ in self._turns
                     for role, text in (('user', user), ('assistant', assistant)))

    def recent_replies(self):
        """Bounded comparison history, separate from the four model/context turns."""
        return tuple(text for text, _ in self._recent)

    def clear(self):
        self._events.clear()
        self._turns.clear(); self._bytes = 0
        self._recent.clear()
        self._recent_bytes = 0
