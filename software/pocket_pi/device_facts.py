"""Application-owned replies to questions about observations and device actions."""
from dataclasses import dataclass
import math
import re
import time
import unicodedata

from .memory import validated_history
from .sensor_input import TTL_MS


@dataclass(frozen=True)
class DeviceFactReply:
    category: str
    text: str


@dataclass(frozen=True)
class SensorObservation:
    device: str
    kind: str
    value: float
    unit: str
    captured_at: float
    source: str
    status: str


@dataclass(frozen=True)
class _Reading:
    device: str
    label: str
    prefix: str
    unit: str
    suffix: str
    bounds: tuple[float, float]
    max_age: float = TTL_MS / 1000


_READINGS = {
    'light_relative': _Reading('mcp3008', '상대 밝기', 'LDR에서 방금 읽은 상대 밝기는',
                               '%', '%', (0, 100)),
    'light': _Reading('bh1750', '조도', 'BH1750에서 방금 측정한 조도는',
                      'lx', ' lx', (0, math.inf)),
    'temperature': _Reading('dht11', '온도', 'DHT11에서 방금 측정한 온도는',
                            '°C', ' °C', (-math.inf, math.inf), max_age=12),
    'humidity': _Reading('dht11', '습도', 'DHT11에서 방금 측정한 상대 습도는',
                         '%', '%', (0, 100), max_age=12),
    'tilt': _Reading('adxl345', '기울기', 'ADXL345에서 방금 측정한 기울기는',
                     '°', '도', (-90, 90)),
}
_MEASURED_CLAUSE = re.compile('|'.join(
    f'{re.escape(reading.prefix)} [\\d.e+\\-]+{re.escape(reading.suffix)}예요'
    for reading in _READINGS.values()
))
_MISSING_READING_SUFFIX = ' 측정값을 확인할 수 없어요'
_MISSING_CLAUSES = {reading.label + _MISSING_READING_SUFFIX for reading in _READINGS.values()}


# Require both a concrete device subject and a request about its actual state
# or operation. Explanations, fictional scenarios and supplied dialogue facts
# remain model questions.
_EXPLANATION = re.compile(
    r"사용법|원리|정의|차이|공식|이유|어떻게.{0,12}(?:보정|연결|측정|사용|설정|작동|설치|계산)|"
    r"하는\s*(?:법|방법)|연결\s*방법|측정\s*방법|"
    r"적정|권장|보통|평균|기준값|설정\s*방법"
)
_FICTION = re.compile(r"가상|상상|가정|대사(?:를|로)|게임\s*(?:속|에서|상황|설정|만들)|역할극|소설|시뮬레이션")
_SUPPLIED_TEXT = re.compile(
    r"(?:내가|제가|사용자가)\s*(?:(?:아까|전에|방금|이미)\s*)?"
    r"(?:말한|알려\s*준|입력한|적은|기록한|전달한|보낸)"
)
_SENSOR_SUBJECT = re.compile(r"온도|조도|밝기|습도|가속도|기울기|몇\s*도|얼마나\s*(?:밝|어두)")
_SENSOR_INSTRUMENT = re.compile(r"센서|측정기|조도계|온도계|습도계|ldr|dht11|bh1750|adxl345")
_SENSOR_CONTEXT = re.compile(
    r"실내|방\s*(?:안|의|이|에서|온도|조도|밝기|습도)|여기|이\s*공간|"
    r"온도.{0,14}조도|조도.{0,14}온도|(?:지금|현재|방금).{0,18}(?:온도|조도|밝기|습도|가속도|기울기)"
)
_SENSOR_QUERY = re.compile(
    r"수치|값|몇|얼마|확인|읽[은었어]|측정|재\s*줘|알려|어때|뭐야|"
    r"(?:온도|조도|밝기|습도|기울기)[는은이가]\s*\?"
)
_READING_SUBJECT = re.compile(
    r"(?:(?:lx|lux|럭스|룩스|%|퍼센트)\s*단위(?:의|로)?\s*)?"
    r"(?:(?P<light>(?:(?:ldr|bh1750)(?:의|에서\s*(?:읽은|측정한))?\s*)?"
    r"(?:(?:상대|절대)\s*)?(?:조도|밝기|얼마나\s*(?:밝|어두)))"
    r"|온\s*습도|온도|(?:상대\s*)?습도|기울기|가속도)"
)
_RELATIVE = re.compile(r"상대\s*(?:조도|밝기)|ldr|%|퍼센트")
_LUX = re.compile(r"럭스|룩스|(?<![a-z])(?:lx|lux)(?![a-z])|절대\s*조도|bh1750")
_CLIMATE = re.compile(r"온\s*습도")
_OTHER_TIME = re.compile(r"어제|그제|아까|이전|지난|내일|모레|다음\s*주")
_AUDIO_SUBJECT = re.compile(r"마이크|스피커|오디오\s*(?:장치|출력)|음성\s*(?:장치|출력)|내\s*목소리|네\s*목소리")
_AUDIO_STATUS = re.compile(
    r"연결\s*(?:됐|되[었는]|상태|확인)|들[려렸었]|(?:소리|목소리).{0,12}(?:났|나[왔오]|들)|"
    r"재생됐|재생되[었는]|작동(?:[했하]|\s*중)|정상\s*인지"
)
_VISUAL_SUBJECT = re.compile(r"카메라|웹캠|c920|동영상|내\s*손가락|내\s*화면|내\s*모습|실제\s*장면")
_VISUAL_CHECK = re.compile(r"보[여였이]|보고\s*있|봤|볼\s*수|몇\s*개|확인|읽혔|들[려렸었]|찍[어었힌]|촬영\s*(?:해|됐)")
# A live visual request can refer to the user's surroundings without naming a camera.
_VISIBLE_OBJECT = re.compile(
    r"(?:손에|눈앞에|내\s*앞에|(?:책상|탁자|테이블)\s*위에)\s*"
    r"(?:든|들고\s*있는|쥔|쥐고\s*있는|놓인|놓아\s*둔|올려\s*(?:둔|놓은))"
)
_APPEARANCE_QUERY = re.compile(
    r"보[여이]|봤|볼\s*수|(?:무슨|어떤|몇|얼마나).{0,12}(?:색|모양|크기|길이|개|장)"
)
_REPORTED_APPEARANCE = re.compile(r"(?:라|다고|이라고)\s*(?:했|말했)|기억나")
_ACTION_SUBJECT = re.compile(
    r"조명|\b불(?:을|이|은)?\b|전등|스위치|창문|(?:현관|방)\s*문|도어락|"
    r"모터|팬|환풍기|로봇|전원|장치|기기|휴대폰|마이크|스피커"
)
_ACTION_CHECK = re.compile(
    r"(?:꺼|켜)\s*(?:주|줘)|껐|켰|꺼졌|켜졌|꺼지|켜지|끄[는고]\s*지|켜\s*졌|꺼\s*졌|"
    r"잠[갔그궈겼]|열[렸었어]|닫[혔았아]|멈[췄춰]|돌[아렸]|"
    r"조작\s*(?:해|했|됐)|동작\s*(?:해|했|됐|중)|움직여|작동(?:[했하]|\s*중)|실행\s*(?:됐|했|해)|"
    r"성공했|읽혔"
)
_OUTDOOR = re.compile(
    r"날씨|기상|일기예보|실외|옥외|야외|바깥|밖(?:의|에|은|이|\s)|외부(?:의|에서)?\s*(?:기온|온도|습도|조도|밝기)"
)
_CONNECTION = re.compile(
    r"(?:장치|기기|센서|온도계|조도계|카메라|웹캠|c920|마이크|스피커).{0,22}(?:연결|인식|꽂혀|꽂혔)|"
    r"(?:연결된|인식된)\s*(?:usb\s*)?(?:장치|기기|센서|카메라|웹캠).{0,15}(?:목록|이름|몇|있[어는]|뭐|알려)"
)
_SCENE_DETAIL = re.compile(r'장면|손가락|내\s*(?:모습|얼굴)|몇\s*개|무슨\s*색|(?:무엇|뭐|뭘).{0,8}보')
_ANIMATION = re.compile(r"(?:애니메이션|즐겨찾기\s*(?:동작|모션)?|캐릭터.{0,10}(?:점프|회전)).{0,10}"
                        r"(?:(?:재생|실행)\s*(?:해|했|됐|되었|시켜)|보여\s*줘|시켜\s*줘|해\s*줘)")
_REPLAY = re.compile(r"리플레이|재생\s*(?:입력|로그|데이터)|시뮬레이션")

_MESSAGES = {
    'sensor_reading': '이 대화에서는 기기가 실제로 읽은 센서 값을 확인할 수 없어요.',
    'audio_status': '이 대화에서는 마이크 연결이나 실제 스피커 출력을 확인할 수 없어요.',
    'visual_observation': '이 대화에서는 카메라나 화면의 실제 장면을 확인할 수 없어요.',
    'device_action': '이 대화에서는 기기를 조작하거나 실제 동작 결과를 확인할 수 없어요.',
    'connection': '이 대화에서는 해당 장치의 연결 상태를 확인할 수 없어요.',
    'replay': '재생 입력은 기록된 예시예요. 현재 기기의 실제 관측으로 확인할 수 없어요.',
    'animation': '화면의 반응 메뉴에서 즐겨찾기를 선택한 뒤 재생해 주세요.',
}


def _requested_readings(question):
    """Provide alternatives only when the question leaves the light unit open."""
    groups = []
    subjects = list(_READING_SUBJECT.finditer(question))
    # A unit belongs to the quantity phrase that contains it.
    light_phrases = [
        question[subject.start():subjects[index + 1].start() if index + 1 < len(subjects) else len(question)]
        for index, subject in enumerate(subjects) if subject.lastgroup == 'light'
    ]
    if light_phrases:
        relative = any(_RELATIVE.search(phrase) for phrase in light_phrases)
        lux = any(_LUX.search(phrase) for phrase in light_phrases)
        if relative or lux:
            if relative:
                groups.append(('light_relative',))
            if lux:
                groups.append(('light',))
        else:
            groups.append(('light', 'light_relative') if '조도' in question else ('light_relative', 'light'))
    if '기울기' in question:
        groups.append(('tilt',))
    if '온도' in question or _CLIMATE.search(question) or (not groups and re.search(r'몇\s*도', question)):
        groups.append(('temperature',))
    if '습도' in question:
        groups.append(('humidity',))
    return groups


def _observed_value(kind, record, now):
    expected = _READINGS[kind]
    if isinstance(record, SensorObservation):
        if (record.device, record.kind, record.unit, record.source, record.status) != (
            expected.device, kind, expected.unit, 'hardware', 'ready'
        ):
            return None
        value, captured = record.value, record.captured_at
        max_age = expected.max_age
    elif kind in ('light', 'tilt') and isinstance(record, tuple) and len(record) == 3:
        # The existing Tk adapter's physical sensor snapshot.
        device, value, captured = record
        if device != expected.device:
            return None
        max_age = 5
    else:
        return None
    try:
        if (type(value) not in (int, float) or not math.isfinite(value)
                or type(captured) not in (int, float) or not math.isfinite(captured)):
            return None
        lower, upper = expected.bounds
        age = now - captured
        within_age = age < max_age if isinstance(record, SensorObservation) else age <= max_age
        if 0 <= age and within_age and lower <= value <= upper:
            return value
    except OverflowError:
        return None


def _reading(question, observations, now):
    # Device observations carry no verified location for an outdoor request.
    if not observations or _OTHER_TIME.search(question) or _OUTDOOR.search(question):
        return None
    clauses = []
    measured = False
    for group in _requested_readings(question):
        for kind in group:
            value = _observed_value(kind, observations.get(kind), now)
            if value is not None:
                reading = _READINGS[kind]
                clauses.append(f'{reading.prefix} {value:g}{reading.suffix}예요')
                measured = True
                break
        else:
            clauses.append(_READINGS[group[0]].label + _MISSING_READING_SUFFIX)
    return '. '.join(clauses) + '.' if measured else None


# Desk Mate's own sensors are always listed; others only when they report.
_BLOCK_KINDS = ('temperature', 'humidity', 'light_relative')
_BLOCK_OPTIONAL = ('light', 'tilt')
OBSERVATION_BLOCK_RULE = ('아래 [센서 관측]에 적힌 값만 실제 관측이야. 값이 "관측 없음"이거나 목록에 없으면 '
                          '숫자나 상태를 지어내지 말고 모른다고 말해. 관측값을 말할 때는 적힌 숫자 그대로 말해.')


def observation_block(observations, now=None):
    """A structured, prompt-ready list of current readings; stale or invalid ones read "관측 없음"."""
    now = time.monotonic() if now is None else now
    observations = observations or {}
    lines = []
    for kind in _BLOCK_KINDS + tuple(kind for kind in _BLOCK_OPTIONAL if kind in observations):
        reading = _READINGS[kind]
        record = observations.get(kind)
        value = _observed_value(kind, record, now)
        if value is None:
            lines.append(f'- {reading.label}: 관측 없음')
        else:
            age = max(0, round(now - record.captured_at)) if isinstance(record, SensorObservation) else 0
            lines.append(f'- {reading.label}: {value:g}{reading.suffix} ({reading.device}, {age}초 전)')
    return '\n'.join([OBSERVATION_BLOCK_RULE, '[센서 관측]', *lines])


def _is_measured_reply(text):
    if not text.endswith('.'):
        return False
    clauses = text[:-1].split('. ')
    return (any(_MEASURED_CLAUSE.fullmatch(clause) for clause in clauses)
            and all(_MEASURED_CLAUSE.fullmatch(clause) or clause in _MISSING_CLAUSES for clause in clauses))


def device_fact_reply(text, character, observations=None):
    """Return a trusted plain-text response or None for a conversational request."""
    if not isinstance(text, str) or not text.strip():
        return None
    question = unicodedata.normalize('NFKC', text).casefold()
    if _REPLAY.search(question) and re.search(r'실제|실측|현재\s*측정', question):
        return DeviceFactReply('replay', _MESSAGES['replay'])
    if any(pattern.search(question) for pattern in (_EXPLANATION, _FICTION, _SUPPLIED_TEXT)):
        return None
    has_instrument = _SENSOR_INSTRUMENT.search(question) is not None
    if _AUDIO_SUBJECT.search(question) and _AUDIO_STATUS.search(question):
        category = 'audio_status'
    elif _CONNECTION.search(question) and not _SCENE_DETAIL.search(question):
        category = 'connection'
    elif ((_VISUAL_SUBJECT.search(question) and _VISUAL_CHECK.search(question))
          or (_VISIBLE_OBJECT.search(question) and _APPEARANCE_QUERY.search(question)
              and not _REPORTED_APPEARANCE.search(question))):
        category = 'visual_observation'
    elif (_SENSOR_SUBJECT.search(question) and _SENSOR_QUERY.search(question)
          and (has_instrument or (_SENSOR_CONTEXT.search(question) and not _OUTDOOR.search(question)))):
        category = 'sensor_reading'
    elif _ACTION_SUBJECT.search(question) and _ACTION_CHECK.search(question):
        category = 'device_action'
    elif _ANIMATION.search(question):
        category = 'animation'
    else:
        return None
    answer = _MESSAGES[category]
    if category == 'sensor_reading':
        answer = _reading(question, observations, time.monotonic()) or answer
    return DeviceFactReply(category, answer)


def model_history(history, character):
    """Project a paired ConversationMemory snapshot without changing the transcript."""
    history = validated_history(history)
    result = []
    for user, assistant in zip(history[::2], history[1::2]):
        fact = device_fact_reply(user[1], character)
        measured = fact and fact.category == 'sensor_reading' and _is_measured_reply(assistant[1])
        if fact is None or (assistant[1] not in (fact.text, f'우라? ({fact.text})') and not measured):
            result.extend((user, assistant))
    return tuple(result)
