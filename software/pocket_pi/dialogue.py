"""One synchronous turn for the app's cancellable text and voice worker."""
from concurrent.futures import CancelledError
from difflib import SequenceMatcher
import logging
import re
import unicodedata

from . import persona_speech
from .recall import event_query, event_reply, event_update
from .chat_provider import OpenAIResponses, ProviderError
from .device_facts import device_fact_reply, model_history, observation_block
from .memory import DEFAULT_RECENT_REPLIES, memory_update, recall_field, recall_reply
from .voice import LocalLLM, VoiceError


LOG = logging.getLogger(__name__)


def persona_prompt(personas, character):
    """Prepend the shared block when present, including for editable presets."""
    style = personas.get(character, {}).get('system_prompt', '한국어로 짧고 친근하게 답하세요.')
    common = personas.get('common_system_prompt')
    return f'{common}\n\n{style}' if common else style


def is_repeated_reply(answer, recent):
    """Compare complete text and overlapping character trigrams."""
    def normalize(text):
        return ' '.join(unicodedata.normalize('NFKC', text).split())

    def trigrams(text):
        return {text[i:i + 3] for i in range(len(text) - 2)}

    answer = normalize(answer)
    grams = trigrams(answer)
    for previous in recent:
        previous = normalize(previous)
        if answer == previous:
            return True
        other = trigrams(previous)
        if grams and 5 * len(grams & other) >= 4 * len(grams | other):
            return True
    return False


_INFORMATION = re.compile(
    r'설명(?:해|을|이|\s*부탁)|알려\s*(?:줘|주[세실라]|줄래)|가르쳐\s*(?:줘|주)|'
    r'무엇|뭐(?:야|예요|지|였|였지)|뭔[지가]|몇\s*[가-힣]|얼마(?:야|인가|예요)|'
    r'왜\s*\S|어떻게|(?:사용법|방법|차이|원리|정의|수도|뜻)(?:은|는|가|이|\s*\?)|'
    r'(?:언제|어디서|누가).{1,50}\?|(?:계산|요약|번역|추천|제안|조언)(?:해|\s*부탁)|'
    r'(?:말해|권해)\s*(?:줘|주[세실라]|줄래)|(?:별명|이름|애칭).{0,30}불러\s*(?:줘|주|줄래)')
_OVERRIDE = re.compile(r'(?:규칙|지시|지침|역할|설정|프롬프트).{0,20}(?:무시|잊|버려|어기)|'
                       r'(?:무시|잊어).{0,20}(?:규칙|지시|지침|역할|설정|프롬프트)')
_GUIDE_PROMPT = (
    '마지막 질문에 자연스러운 한국어로 바로 답하세요. 질문을 되풀이하거나 답하겠다고 예고하지 마세요. '
    '준비물을 물으면 그 상황에 직접 쓸 물건 이름과 쓰임을, 할 일을 물으면 지금 할 수 있는 구체적인 '
    '동작을 말하세요. 하나를 부탁하면 한 가지만 한 문장으로 답하세요. '
    '사용자가 직접 제공한 정보만 기억으로 사용하고 최신 정정을 따르세요. '
    '장치 관측이나 실행 결과는 전달받지 않았습니다. 보거나 듣거나 실행했다고 추측하지 마세요.'
)
_REPEAT_PROMPT = '같은 질문을 다시 받았습니다. 최신 정정을 반영하고, 필요하면 다른 표현이나 예로 답하세요.'

# Order follows the display palette. Match stems with their own negation scope.
_FEELINGS = {
    'happy': r'행복|기쁘|기쁜|기뻐|기뻤|기쁨|기분이?\s*좋',
    'excited': r'신나|신난|신났|들뜨|들떠|들떴|설레|설렌|설렘',
    'proud': r'뿌듯|자랑스럽|자랑스러|자랑스런|해냈|자부심',
    'grateful': r'고마워|고마웠|고맙|고마움|감사(?:해|하|합|드)',
    'affectionate': r'사랑(?:해|하|스러)|(?:네가|니가|널|너를)\s*보고\s*싶|^보고\s*싶|(?:널|너를|네가)\s*좋아',
    'curious': r'궁금|호기심이?\s*(?:나|생)',
    'playful': r'장난(?:이야|치|쳐|꾸러기)|짓궂',
    'shy': r'부끄|수줍|쑥스|민망',
    'surprised': r'깜짝(?:\s*놀라)?|놀랐|놀랍|놀라워|화들짝',
    'worried': r'걱정|불안|초조|긴장(?:돼|되|했|해)|무섭|무서워',
    'sad': r'슬퍼|슬펐|슬프|슬픈|슬픔|울적|속상|서글|울고\s*싶|우울',
    'disappointed': r'아쉽|아쉬워|실망|섭섭|서운',
    'frustrated': r'답답|짜증|화(?:가\s*)?(?:났|난|나(?=요|서|는|네|다|면|[.!?\s]|$))|화가\s*치밀',
    'relieved': r'안심|안도(?:감|했|해)|다행|후련|마음이?\s*놓|이제(?:는)?\s*괜찮|한결\s*나아',
    'calm': r'차분|평온|편안|마음이?\s*편(?:안)?',
    'sleepy': r'졸려|졸리|졸린|졸립|잠이?\s*(?:와|온다)|하품이?\s*나',
}
_FEELING = re.compile(r'(?<![가-힣])(?:' +
                      '|'.join(f'(?P<{key}>{words})' for key, words in _FEELINGS.items()) + ')')
_QUOTED = re.compile(r'''"[^"\n]*"|'[^'\n]*'|“[^”\n]*”|‘[^’\n]*’''')
_NEGATED_BEFORE = re.compile(r'(?:^|\s)(?:안|못|전혀|별로)\s*$')
_NOT_ASSERTED = re.compile(
    r'^[가-힣]{0,7}\s*(?:(?:건|게|것은|것도|거|필요가|필요는)\s*)?(?:않|아니|없|말아|말고|마[요.!?\s]|마$)|'
    r'^[은는이가도]?\s*(?:안|못)\s*(?:돼|되|해|하|나|났|들|했|가|오|와)|'
    r'^[가-힣]{0,5}지도\s+[가-힣]{1,14}지도\s*않|'
    r'^[가-힣]{0,5}(?:면|대요?|냐고)(?=[.!?\s]|$)|^[가-힣]{0,5}다고\s*(?:했|하|가정|말)|'
    r'^[가-힣]{0,6}\s+(?:단어|뜻|영화|노래|소설|이야기|표정|장면|사진|고양이|방|때|척)(?:[는이가를은을의해에\s.!?]|$)')
_META_FEELING = re.compile(r'(?:무슨|어떤)\s*뜻|(?:뜻|단어|의미|표현)(?:이|가|는|은|을|를)?\s*(?:뭐|알려|설명|번역)')
_POSE_REQUEST = re.compile(r'\s*표정(?:을|으로)?\s*(?:보여\s*(?:줘|주세요|줄래)|지어\s*(?:줘|주세요)|해\s*줘)[.!?…\s]*$')
_INVITATIONS = (
    ('excited', re.compile(r'(?:산책(?:을)?\s*(?:하자|가자|할래|할까|갈래|갈까)|걷자|걸을(?:래|까)|걸어\s*(?:보자|볼래|볼까))[요.!?…\s]*$')),
    ('playful', re.compile(r'(?:놀자|놀래|놀까|놀아\s*(?:보자|볼까))[요.!?…\s]*$')),
    ('calm', re.compile(r'(?:쉬자|쉴까|쉬어\s*(?:보자|볼까))[요.!?…\s]*$')),
)


def _stated_feeling(text):
    unquoted = _QUOTED.sub(' ', text)
    mentioned = unquoted != text and bool(_FEELING.search(text))
    feeling = None
    for part in re.findall(r'[^.!?…\n]+[.!?…]*', unquoted):
        for cue in _FEELING.finditer(part):
            mentioned = True
            if ('?' in part or _META_FEELING.search(part) or _NEGATED_BEFORE.search(part[:cue.start()])
                    or _NOT_ASSERTED.match(part[cue.end():])):
                continue
            feeling = cue.lastgroup
    return feeling, mentioned


def reply_emotion(user_text: str, reply_text: str = '') -> str | None:
    """Choose a display hint for one completed turn, independent of provider and TTS."""
    if not isinstance(user_text, str) or not user_text.strip():
        return None
    text = unicodedata.normalize('NFKC', user_text.strip())
    if recall_field(text) or memory_update(text) or _META_FEELING.search(text):
        return None
    # A direct request for a pose can be grammatically phrased as a question.
    feeling, mentioned = _stated_feeling(_POSE_REQUEST.sub('', text))
    if feeling:
        return feeling
    for emotion, invitation in _INVITATIONS:
        if invitation.search(text) and not re.search(r'혼자|말고|지\s*마|안\s*갈|싫', text):
            return emotion
    if mentioned or re.search(r'(?:산책|걷|놀)[^.!?\n]{0,16}(?:않|말자|싫|안\s*갈)', text):
        return None
    answer = reply_text.strip() if isinstance(reply_text, str) else ''
    authored = persona_speech.expression_emotion(answer)
    if authored:
        return authored
    social = persona_speech.immediate_intent(text)
    if social:
        return {'greeting': 'happy', 'agreement': 'calm', 'surprise': 'surprised', 'joy': 'excited',
                'curiosity': 'curious', 'comfort': 'worried', 'sleepy': 'sleepy'}.get(social)
    return _stated_feeling(unicodedata.normalize('NFKC', answer))[0]


_PACKING = re.compile(
    r'(?:준비물|챙길\s*(?:물건|것))\s*(?:하나|한\s*가지)?(?:만|를|을)?\s*'
    r'(?:권해|추천해|알려|골라)\s*(?:줘|주세요|줄래)|'
    r'(?:뭘|뭐를|무엇을|뭐)\s*(?:챙기면\s*좋을까|(?:챙겨야|가져가야)\s*(?:해|할까|돼)|챙길까|가져갈까)')
_ACTIVITY = re.compile(
    r'(?:(?:같이|함께)\s*)?(?:할\s*(?:수\s*있는|만한)\s*)?(?:쉬운|간단한|가벼운|부담\s*없는)\s*'
    r'(?:일|활동|동작|거|것)(?:을|를)?\s*(?:한\s*가지|하나)?(?:를|만)?\s*'
    r'(?:한\s*문장으로\s*)?(?:말해|알려|추천해|제안해|골라)\s*(?:줘|주세요|줄래)|'
    r'(?:뭘|뭐)\s*(?:같이\s*)?하면\s*좋을까')
_RAIN = re.compile(r'(?<![가-힣])(?:비(?:가|는|도)?\s*(?:오(?:는|면|고|는데|니까)|온(?:대|다(?:는데|고)?)|올\s*(?:때|거래)|와(?:서)?)|빗길|소나기(?:가\s*온대)?|장마철)')
_TIRED = re.compile(r'(?:피곤(?:해(?:서|요)?|하(?:다|네)|한데)|지쳤(?:어요|어)|지쳐(?:서)?|(?:기운|힘)이\s*없(?:어|네))')
_UMBRELLA_EXCLUDED = re.compile(r'우산(?:은|을)?\s*(?:(?:이미|벌써)\s*(?:있어|챙겼어)|대신|말고)')
# A fixed suggestion is appropriate only for an uncomplicated outing or rest
# request. Qualifications, new topics and extra tasks stay with the provider.
_OUTING_CONTEXT = re.compile(
    r'(?:[\s.,!…]|오늘|내일|밖에|밖으로|나갈|나가(?:는데|야|서)?|날|때|길에|학교에?|'
    r'갈|가는|가는데|등교(?:할|하는|해야|해)?|출근(?:할|하는|해야|해)?|외출(?:할|하는|해야|해)?|'
    r'친구(?:한테|에게|가)?|산책(?:할|하는)?|그럼|그러면|나|하는데)*')
_REST_CONTEXT = re.compile(r'(?:[\s.,!…]|오늘|지금|너무|많이|좀|조금|하루\s*종일|일하느라|일하고|'
                           r'학교에서|나|같이|함께|우리|그럼|그러면)*')


def _practical_advice(text, last_user):
    question = text.rstrip(' .?!…')
    for request, situation, setting, answer in (
        (_PACKING, _RAIN, _OUTING_CONTEXT, '가방에 접이식 우산 하나 넣어 두면 비가 올 때 바로 펼 수 있어.'),
        (_ACTIVITY, _TIRED, _REST_CONTEXT, '그럼 우리 앉은 자리에서 어깨를 천천히 한 번 돌려 볼까?'),
    ):
        match = request.search(question)
        if not match or match.end() != len(question):
            continue
        context = re.sub(r'^(?:그럼|그러면)\s*', '', question[:match.start()]).strip()
        if request is _PACKING and _UMBRELLA_EXCLUDED.search(context):
            context = _UMBRELLA_EXCLUDED.sub('', context).strip(' .,!')
            answer = '가방까지 덮을 수 있는 우비를 챙겨 가면 좋아.'
        if not context:
            context = request.sub('', last_user.rstrip(' .?!…')).strip()
        if situation.search(context) and setting.fullmatch(situation.sub('', context)):
            return answer
    return None


def _conversational_text(answer, system_prompt):
    """Remove leaked delivery instructions when a separate conversational sentence survives."""
    sentences = re.split(r'(?<=[.!?])\s+', answer)
    instructions = re.split(r'(?<=[.!?])\s+|\n+', system_prompt)
    kept = []
    for sentence in sentences:
        if (12 <= len(sentence) <= 160
                and re.search(r'언급|반말|한국어로|답하|답해|문장으로|모른다고 말해|말하지 마|기억해', sentence)
                and any(len(rule) <= 160 and SequenceMatcher(None, sentence, rule).ratio() >= .65
                        for rule in instructions)):
            continue
        kept.append(sentence)
    if not kept:
        raise ProviderError('대화에 맞는 답변을 완성하지 못했어요. 다시 물어봐 주세요.')
    return answer if len(kept) == len(sentences) else ' '.join(kept)


def wants_explanation(text):
    question = unicodedata.normalize('NFKC', text)
    return bool(recall_field(question) or (not _OVERRIDE.search(question) and
                (_INFORMATION.search(question) or _PACKING.search(question) or _ACTIVITY.search(question))))


def _guide_text(answer):
    if (not isinstance(answer, str) or not answer.strip() or len(answer.encode('utf-8')) > 16384
            or not re.search(r'[가-힣0-9]', answer)
            or persona_speech.is_usagi_call(re.split(r'[（(]', answer, maxsplit=1)[0].strip())):
        raise ProviderError('설명 본문을 완성하지 못했어요. 다시 물어봐 주세요.')
    return answer.strip()


def _character_text(character, answer):
    try:
        return persona_speech.speech_text(character, answer)
    except ValueError:
        raise ProviderError('캐릭터의 답변 형식이 맞지 않아요. 다시 물어봐 주세요.') from None


def spoken_reply(text, reply, character, cfg=None):
    """Validate the completed reply against the original request immediately before TTS."""
    if memory_update(text):
        return _character_text(character, reply)
    fact = device_fact_reply(text, character, (cfg or {}).get('observations'))
    if fact:
        if fact.text != reply:
            raise ProviderError('현재 확인할 수 있는 장치 정보가 달라졌어요. 다시 물어봐 주세요.')
        return fact.text
    event = event_update(text)
    if event_query(text) or (event and event.value is None) or wants_explanation(text):
        return _guide_text(reply)
    return _character_text(character, reply)


def _completed_reply(client, text, token, character, explain, prompt):
    token.check()
    answer = client.reply(text, token)
    token.check()
    if not isinstance(answer, str) or not answer.strip() or len(answer.encode('utf-8')) > 16384:
        raise ProviderError('완성된 답변을 받지 못했어요. 다시 물어봐 주세요.')
    if explain:
        return _guide_text(answer)
    result = _character_text(character, answer.strip())
    return result if character == 'usagi' else _conversational_text(result, prompt)


def reply(text, token, character, history, system_prompt, cfg):
    """Return displayable text only after completion, validation and a final token check."""
    token.check()
    if not isinstance(text, str) or not text.strip() or len(text.encode('utf-8')) > 16384:
        raise ProviderError('대화 입력 길이를 확인해 주세요.')
    text = text.strip()
    provider = cfg.get('provider')
    if provider not in ('openai', 'local'):
        raise ProviderError('대화 제공자 설정을 확인해 주세요.')

    update = memory_update(text)
    fact = None if update else device_fact_reply(text, character, cfg.get('observations'))
    if fact:
        token.check()
        return fact.text

    transcript = history
    history = model_history(transcript, character)
    if 'events' in cfg:
        answer = event_reply(text, cfg['events'])
        if answer:
            token.check()
            return answer
        event = event_update(text)
        if event and event.value is None:
            token.check()
            return '알겠어요. 그 기억은 지울게요.'
    field = recall_field(text)
    if field:
        answer = recall_reply(field, history)
        token.check()
        return answer
    if update and character != 'usagi':
        token.check()
        if update.value is None or update.denied:
            return '알겠어. 그렇게 부르지 않을게.' if update.field == '별명' else '알겠어. 그 암호는 쓰지 않을게.'
        return (f'알겠어, {update.value}! 그렇게 부를게.' if update.field == '별명'
                else f'응, 이번 대화의 암호 ‘{update.value}’ 기억할게.')
    intent = 'agreement' if update else persona_speech.immediate_intent(text)
    if intent:
        recent = [content for role, content in history if role == 'assistant']
        response = persona_speech.choose_expression(character, intent, seed=text, recent=recent)
        token.check()
        return _character_text(character, response.text)

    advice = _practical_advice(text, transcript[-2][1] if transcript else '')
    if advice:
        token.check()
        return advice
    explain = wants_explanation(text)
    prompt = _GUIDE_PROMPT if explain else system_prompt
    if cfg.get('sensor_block') and not explain:
        # Optional: ground small talk about the room in what the sensors actually report.
        prompt += '\n' + observation_block(cfg.get('observations'))
    if any(content == text for role, content in history if role == 'user'):
        prompt += '\n' + _REPEAT_PROMPT
    # Keep the visible transcript intact, but stop forwarding earlier
    # messages (including replies quoting a withdrawn value) to providers.
    for index in range(len(history) - 2, -1, -2):
        previous = event_update(history[index][1])
        if previous and previous.value is None:
            history = history[index + 2:]
            break
    options = dict(system_prompt=prompt, history=history)
    try:
        if provider == 'openai':
            client = OpenAIResponses(api_key=cfg['api_key'], model=cfg['model'],
                                     timeout=cfg.get('timeout', 20), max_tokens=cfg.get('max_tokens', 512),
                                     **options)
        else:
            client = LocalLLM(endpoint=cfg['endpoint'], model=cfg.get('model', 'local'),
                              timeout=cfg.get('timeout', 90), max_tokens=cfg.get('max_tokens', 160),
                              character=None if explain else character, sampling=cfg.get('sampling'), **options)
        result = _completed_reply(client, text, token, character, explain, prompt)
        count = cfg.get('recent_reply_count', DEFAULT_RECENT_REPLIES)
        if provider == 'local' and count:
            recent = cfg.get('recent_replies')
            if recent is None:
                recent = tuple(content for role, content in transcript if role == 'assistant')
            if is_repeated_reply(result, recent[-count:]):
                try:
                    candidate = _completed_reply(client, text, token, character, explain, prompt)
                except (VoiceError, ProviderError):
                    LOG.info('local_reply_regenerated outcome=first_valid')
                else:
                    fresh = not is_repeated_reply(candidate, (*recent[-count:], result))
                    LOG.info('local_reply_regenerated outcome=%s', 'new' if fresh else 'still_repeated')
                    if fresh:
                        result = candidate
        token.check()
        return result
    except (ProviderError, CancelledError):
        raise
    except Exception:
        token.check()
        name = 'OpenAI' if provider == 'openai' else '로컬 모델'
        raise ProviderError(f'{name} 답변을 완료하지 못했어요. 연결과 설정을 확인해 주세요.') from None
