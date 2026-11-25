"""Application replies for direct device questions when chat has no device evidence."""
from dataclasses import dataclass
import re
import unicodedata


@dataclass(frozen=True)
class DeviceFactReply:
    category: str
    text: str


# Require both a concrete device subject and a request about its actual state
# or operation. Explanations, fictional scenarios and supplied dialogue facts
# remain model questions.
_EXPLANATION = re.compile(
    r"사용법|원리|정의|차이|공식|이유|어떻게|하는\s*(?:법|방법)|연결\s*방법|측정\s*방법|"
    r"적정|권장|보통|평균|기준값|설정\s*방법"
)
_FICTION = re.compile(r"가상|상상|가정|대사(?:를|로)|게임\s*(?:속|에서|상황|설정|만들)|역할극|소설|시뮬레이션")
_SUPPLIED_TEXT = re.compile(
    r"(?:내가|제가|사용자가)\s*(?:(?:아까|전에|방금|이미)\s*)?"
    r"(?:말한|알려\s*준|입력한|적은|기록한|전달한|보낸)"
)
_SENSOR_SUBJECT = re.compile(r"온도|조도|습도|가속도|기울기|몇\s*도|얼마나\s*(?:밝|어두)")
_SENSOR_INSTRUMENT = re.compile(r"센서|측정기|조도계|온도계")
_SENSOR_CONTEXT = re.compile(
    r"실내|방\s*(?:안|의|이|에서|온도|조도)|여기|이\s*공간|"
    r"온도.{0,14}조도|조도.{0,14}온도|(?:지금|현재|방금).{0,18}(?:조도|습도|가속도|기울기)"
)
_SENSOR_QUERY = re.compile(r"수치|값|몇|얼마|확인|읽[은었어]|측정|재\s*줘|알려")
_AUDIO_SUBJECT = re.compile(r"마이크|스피커|오디오\s*(?:장치|출력)|음성\s*(?:장치|출력)|내\s*목소리|네\s*목소리")
_AUDIO_STATUS = re.compile(
    r"연결\s*(?:됐|되[었는]|상태|확인)|들[려렸었]|(?:소리|목소리).{0,12}(?:났|나[왔오]|들)|"
    r"재생됐|재생되[었는]|작동(?:[했하]|\s*중)|정상\s*인지"
)
_VISUAL_SUBJECT = re.compile(r"카메라|웹캠|동영상|내\s*손가락|내\s*화면|내\s*모습|실제\s*장면")
_VISUAL_CHECK = re.compile(r"보[여였이]|봤|볼\s*수|몇\s*개|확인|읽혔|들[려렸었]|찍[어었]|촬영\s*(?:해|됐)")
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
_OUTDOOR = re.compile(r"날씨|기상|일기예보|실외|야외|밖(?:의|에|은|이|\s)")

_MESSAGES = {
    'sensor_reading': '이 대화에서는 기기가 실제로 읽은 센서 값을 확인할 수 없어요.',
    'audio_status': '이 대화에서는 마이크 연결이나 실제 스피커 출력을 확인할 수 없어요.',
    'visual_observation': '이 대화에서는 카메라나 화면의 실제 장면을 확인할 수 없어요.',
    'device_action': '이 대화에서는 기기를 조작하거나 실제 동작 결과를 확인할 수 없어요.',
}


def device_fact_reply(text, character):
    """Return an app reply for a recognized direct request, or None for model routing.

    Use only when the dialogue path has no trusted device observation or action
    record. This recognition covers explicit requests, not every paraphrase.
    """
    if not isinstance(text, str) or not text.strip():
        return None
    question = unicodedata.normalize('NFKC', text).casefold()
    if any(pattern.search(question) for pattern in (_EXPLANATION, _FICTION, _SUPPLIED_TEXT)):
        return None
    has_instrument = _SENSOR_INSTRUMENT.search(question) is not None
    if _AUDIO_SUBJECT.search(question) and _AUDIO_STATUS.search(question):
        category = 'audio_status'
    elif ((_VISUAL_SUBJECT.search(question) and _VISUAL_CHECK.search(question))
          or (_VISIBLE_OBJECT.search(question) and _APPEARANCE_QUERY.search(question)
              and not _REPORTED_APPEARANCE.search(question))):
        category = 'visual_observation'
    elif (_SENSOR_SUBJECT.search(question) and _SENSOR_QUERY.search(question)
          and (has_instrument or (_SENSOR_CONTEXT.search(question) and not _OUTDOOR.search(question)))):
        category = 'sensor_reading'
    elif _ACTION_SUBJECT.search(question) and _ACTION_CHECK.search(question):
        category = 'device_action'
    else:
        return None
    answer = _MESSAGES[category]
    if character == 'usagi':
        answer = f'우라? ({answer})'
    return DeviceFactReply(category, answer)


def model_history(history, character):
    """Project a paired ConversationMemory snapshot without changing the transcript."""
    if len(history) % 2:
        return tuple(history)  # Preserve malformed input for the adapter to reject.
    result = []
    for user, assistant in zip(history[::2], history[1::2]):
        fact = (device_fact_reply(user[1], character)
                if user[0] == 'user' and assistant[0] == 'assistant' else None)
        if fact is None or assistant[1] != fact.text:
            result.extend((user, assistant))
    return tuple(result)
