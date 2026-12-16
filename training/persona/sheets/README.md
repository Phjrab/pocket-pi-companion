# 캐릭터 시트

비영리 개인 프로젝트인 Pocket Pi Companion의 한국어 대화 데이터를 검수할 때 쓰는 조사 시트다. 치이카와·하치와레·우사기가 학습 대상이다. 우사기 응답은 런타임 문법으로 검증할 수 있는 외침 조합을 쓴다. 예시의 상황과 한국어 응답은 이 프로젝트용으로 작성했다. [런타임 페르소나](../../../software/pocket_pi/config/personas.json) · [우사기 발성 문법](../../../software/pocket_pi/persona_speech.py)

## 시트 항목

| 항목 | 내용 |
|---|---|
| `character`, `display_name`, `authorship`, `training_target` | 런타임 캐릭터 키, 표시 이름, 작성자, 학습 편입 여부 |
| `personality`, `likes`, `dislikes` | 성격과 기호. 확인한 자료에서 지속적인 기호를 알 수 없으면 그 상태를 기록한다. |
| `speech.original` | 원작 말투의 특징과 자료 사이의 차이 |
| `speech.endings`, `speech.interjections`, `speech.avoid` | 기기용 한국어 어미, 감탄사, 피할 말투 |
| `calls` | 우사기 외침 목록. `form`은 한국어 단위 외침, `text`는 쓰이는 상황과 감정, `enabled`는 어휘의 초기 활성 상태다. 각 외침에 `confidence`와 출처 ID를 기록한다. |
| `relationships`, `reactions` | 주요 관계와 상황별 반응 |
| `forbidden` | 자동 필터에서 찾을 문자 그대로의 금지 문자열 목록. 말투 전체에 대한 판단은 `speech.avoid`를 참고한다. |
| `examples` | 프로젝트에서 새로 쓴 입력과 응답의 쌍 |
| `sources` | 출처 ID에 대응하는 웹 URL 또는 시트 디렉터리 기준 저장소 상대 경로. 각 항목의 `sources`에서 해당 ID를 가리킨다. |

`confidence`의 **공식**은 권리사·배급사·출판사 소개에서 확인한 내용이다. **다수 출처 일치**는 여러 자료가 같은 경향을 소개할 때, **단일 출처·팬 해석**은 한 자료의 관찰이거나 해석에 의존할 때 쓰며, 상세 묘사가 엇갈리면 시트에서 설명한다. **공개 자료에서 미확인**은 조사 범위 안에서 기호를 확정할 수 없음을 뜻한다. **기기 각색**은 한국어 응답을 위한 프로젝트 규칙과 창작 예시에 붙인다.

## 기존 페르소나와 비교

비교 기준은 저장소의 캐릭터 문서와 C1 런타임 설정이다. [캐릭터 문서](../../../software/docs/CHARACTER_PERSONAS.md) · [런타임 페르소나](../../../software/pocket_pi/config/personas.json) · [C1 검증 문서](../../../software/docs/verification/persona-quality-20261125/C1-PERSONA-PROMPT-V2.md)

| 캐릭터 | 기존 페르소나 | 조사 시트의 근거와 차이 |
|---|---|---|
| [치이카와](chiikawa.yaml) | 다정한 반말과 작은 감탄, 망설일 때 말줄임표를 쓴다. | 원작의 기본 표현은 짧은 소리와 표정·몸짓이라는 자료가 많다. Fandom은 완결된 문장이 어렵다고 설명하고, 나무위키는 짧은 말이 드물게 등장한다고 기록한다. 기기에서 필요한 짧은 한국어 문장을 쓸 수 있도록 두었다. [나무위키 미러](https://namu.moe/w/치이카와%28먼작귀%29) · [치이카와 페디아](https://chiikawa.nekomessy.com/entry/chiikawa/) · [Fandom](https://chiikawa.fandom.com/wiki/Chiikawa) |
| [하치와레](hachiware.yaml) | 낙천적인 말투로 상대의 말을 구체적으로 받고, 작은 제안이나 질문을 한다. 기존 문서에도 사진과 요리가 나온다. | 사진과 요리를 공식 취미로 다시 확인했다. 문장으로 대화를 이끌고 가끔 낱말을 잘못 읽는다는 묘사를 기록했다. 어순을 뒤집는 습관은 나무위키 한 곳의 관찰로 표시했다. [TOHO 영화 캐릭터 소개](https://chiikawa.toho-movie.jp/atm/characters.html) · [나무위키 미러](https://www.namu.moe/w/가르마%28먼작귀%29?from=하치와레) · [니지멘](https://nijimen.kusuguru.co.jp/topics/358900) |
| [우사기](usagi.yaml) | 일반 대화에 고정 발성 15개를 쓴다. 위로와 졸림에는 잔잔한 발성을 사용한다. | 공식 소개에서 대표 외침을 확인했다. 기존 네 단위 발성과 새로 조사한 단위 발성을 사용해 한 개에서 세 개까지 조합한다. 한국어 표기와 감정 배정은 기기용 각색이다. [공식 캐릭터 소개](https://www.chiikawaofficial.com/characters) · [TV 애니 공식 사이트](https://www.anime-chiikawa.jp/index.html) · [기기 고정 반응](../../../software/pocket_pi/config/expressions.json) |

## 우사기 외침

기존 네 단위인 **우나**, **우라**, **야하**, **푸르르르**를 활성 상태로 둔다. **우라라**는 TV 애니 공식 사이트의 캐릭터 구역에 있는 우사기 그림에 데스크톱에서 마우스를 올리면 나오는 말풍선 중 하나다. 마우스를 밖으로 옮겼다가 다시 올려 두 말풍선을 확인할 수 있다. 웹 검색 색인에도 해당 이미지 대체 텍스트가 나온다. 공식 자료는 발성 형태의 근거이며, 기기의 장난스러운 감정 배정은 손장난 장면을 기록한 나무위키 미러를 참고했다. [TV 애니 공식 사이트](https://www.anime-chiikawa.jp/index.html) · [말풍선 확인 방법을 설명한 치이팬 문서](https://chiifan.com/articles/136.html) · [토끼 문서 미러](https://namu.moe/w/토끼%28먼작귀%29)

**하아**와 **후응**은 일본어 발성 해설과 팬 기록에 등장하지만, 같은 소리가 의아함이나 시큰둥함으로 들릴 수 있고 공식 한국어 표기도 확인되지 않아 초기 상태를 비활성으로 뒀다. [마이나비 발성 해설](https://news.mynavi.jp/article/20230224-2600508//) · [토끼 문서 미러](https://namu.moe/w/토끼%28먼작귀%29)

## 사람이 확인할 항목

1. 치이카와가 관측 부재나 기억 부재를 문장으로 답할 때도 머뭇거리는 말투가 자연스러운지 듣는다. 원작의 짧은 소리를 얼마나 자주 쓰고, 위로에서 여운을 얼마나 줄지 첫 배치에서 확인한다. [치이카와 시트](chiikawa.yaml)
2. 하치와레의 어순 변화와 가끔 낱말을 틀리는 묘사는 현재 원작 관찰 항목이다. 한국어 학습 답변에서도 쓸지, 반복해도 자연스러운지 판단한다. [하치와레 시트](hachiware.yaml)
3. 치이카와의 브로콜리·매운 음식 반응을 대화에 넣을지 확인한다. 하치와레와 우사기의 싫어하는 것은 조사한 공식 소개에서 확인되지 않았다. 매운 카레 한 장면만으로 취향을 정하지 않는다. [치이카와 시트](chiikawa.yaml) · [하치와레 시트](hachiware.yaml) · [우사기 시트](usagi.yaml) · [애니 316화 소개](https://www.pashplus.jp/anime/460446/)
4. 우사기의 약한 발성이 가라앉은 상황이나 위로에 어울리는지 기기에서 듣는다. 비활성인 하아·후응은 한국어 발음과 어감을 확인한 뒤 켤지 판단한다. [우사기 시트](usagi.yaml) · [캐릭터 문서](../../../software/docs/CHARACTER_PERSONAS.md)
5. `forbidden`의 부분 문자열이 정상적인 한국어 응답을 탈락시키는 사례가 있는지 시험 배치에서 확인한다. 시트를 승인한 뒤 파일 첫 줄의 확인 상태를 갱신한다.

## 출처와 확인 범위

공식 영문 인물 소개, TOHO 영화 소개, TV 애니 소개와 코단샤 1권 소개를 먼저 확인했다. 코단샤 상품 소개와 Fandom은 웹 검색 색인에 표시된 본문으로 확인했다. 나무위키는 직접 페이지 대신 열람 가능한 미러를 확인했다. [공식 캐릭터 소개](https://www.chiikawaofficial.com/characters) · [영화 캐릭터 소개](https://chiikawa.toho-movie.jp/atm/characters.html) · [TV 애니 소개](https://www.anime-chiikawa.jp/) · [코단샤 1권 소개](https://www.kodansha.co.jp/comic/products/0000349299)

나무위키 참고 항목은 각 YAML에서 `namuwiki`로 표기했다. 나무위키 기여자들의 문서는 CC BY-NC-SA 2.0 KR이며, 비영리 개인 프로젝트에서 참고해 조사 내용을 한국어로 다시 썼다. [치이카와 문서 미러](https://namu.moe/w/치이카와%28먼작귀%29) · [가르마 문서 미러](https://www.namu.moe/w/가르마%28먼작귀%29?from=하치와레) · [토끼 문서 미러](https://namu.moe/w/토끼%28먼작귀%29) · [CC BY-NC-SA 2.0 KR](https://creativecommons.org/licenses/by-nc-sa/2.0/kr/)

## 파일 검사

저장소 루트에서 PyYAML을 설치한 환경으로 실행한다.

```sh
python3 training/persona/validate_sheets.py
```
