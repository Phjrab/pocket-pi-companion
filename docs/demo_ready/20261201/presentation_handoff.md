# Pocket Pi 12월 2일 발표 인계

발표 기준은 `integrate/desk-mate-web-20261129`의 `159c215066d812282360358cac0a3abf8ee37ac8`이다. 원본 ASCII 제작자는 `miya__dev`다. 화면에는 원작자 ZIP과 파일 해시를 확인한 우사기·치이카와·하치와레를 사용한다. [기준 통합 검증](../../desk_mate_integration/VALIDATION.md) · [실행 프로필과 밝기 보정](../../desk_mate_integration/RUNBOOK.md)

## 발표 22–23쪽 손동작 후속 구현

홈의 **손동작**으로 캐릭터를 집고 옮긴 뒤 놓을 수 있다. Mac에서 손 사진을 입력 영상으로 사용해 실제 MediaPipe 모델과 앱 조작을 함께 확인했다. 12월 2일 Pi 실물 검증은 대기 중이다. [모델 검증·화면·결과](../20261202/hand/REAL_MODEL.md)

## 12월 2일 시연 피드백 반영

개선본은 홈 오른쪽 아래에 밝기·온도·습도를 표시한다. 어두울 때는 트리의 조명이, 밝을 때는 초록 잎이 두드러진다. 원본 캐릭터의 대기 상태는 **졸림** 또는 **활기참**으로 표시되며, 애니메이션을 켜면 표정에도 반영된다. [트리 비교·홈 온습도·풀이 후 추가 질문 화면](../20261202/I6_HANDOFF.md)

Mac에서 실제 Tesseract 5.5.5와 한글·영어 데이터를 설치한 임시 환경으로 앱의 로컬 OCR 경로를 시험했다. 합성 문제 사진에서 “다음 문제를 풀어 보세요.”와 숫자식 12 + 34를 HTTP 200으로 읽었다. 풀이 API가 설정된 경우 사진만으로도 제출할 수 있고, 첫 풀이 후 **이 문제에 추가 질문**에서 원문과 답을 문맥으로 사용한다. 촬영과 글자 읽기는 풀이 제출과 독립적이다. Pi는 이날 접속할 수 없어 새 버전 배포와 Pi의 OCR 설치, 카메라 재촬영은 미검증이다. [Pi 설치·확인 순서](RUNBOOK.md#문제-모드와-한글영어-ocr)

## 12월 1일 오후 실물 업데이트

[Pi 5 키오스크 홈 원본 PNG](captures/pi5-live-home.png) · [실행 버전·측정 결과·복구 방법](PI5_LIVE.md)

12월 1일 오후, HDMI에 연결된 Pi 5의 1280×800 Chromium에서 개선본을 실행했다. 발표에서는 실물 조이스틱으로 홈 캐릭터가 바뀌었고, MCP3008의 CH1(Y)과 CH2(X)가 각각 움직임을 읽었다고 설명할 수 있다. 센서 질문에는 상대 밝기 32%, 온도 24.5 °C와 습도 53%가 표시됐다. 일반 한국어 질문 한 건은 로컬 모델이 6.1초에 응답했다. 실물 버튼 조작 보고 직후 대화 패널을 확인했다. 빠른 메뉴·타이머의 단계별 캡처는 아래의 Mac 합성 검사 자료를 사용한다.

## 기준 버전에 구현된 기능

| 주제 | 발표용 설명 |
|---|---|
| 캐릭터 중심 홈 | 원본 ASCII 캐릭터 3종과 전시 캐릭터 7종을 한 선택기에서 고른다. 공용 배경 선택기에서 방과 자동 시간대, 겨울 나무와 스노우볼을 선택할 수 있다. |
| 로컬 대화 | 사이드 채팅을 열어도 홈 캐릭터가 유지된다. 일반 텍스트 대화의 Pi 5 실행 기록에서 Qwen3-1.7B Q4_K_M이 응답했다. |
| 공부 | 문제 사진·텍스트를 준비한 뒤 사용자가 제출하면 풀이를 요청한다. 후속 질문은 같은 문제에 이어진다. 카메라 미리보기와 OCR 준비 단계의 외부 생성 호출은 합성 검사에서 0건이었다. |
| 책상 도구 | 도크에서 집중 시간, 피아노, 게임과 센서 패널을 연다. 집중 시간에는 경과 시간과 카운트다운 모드가 있다. |
| 센서와 조명 | MCP3008로 LDR의 상대 밝기를 읽고 어두움·밝음 기준으로 보정한다. 실장치 샘플이 25% 미만으로 15초 지속되면 화면에 조명 안내를 표시한다. DHT11 온도·습도와 LDR 상대 밝기는 장치 화면에서 확인한다. |

## 기준 웹 화면

2026-12-01 15:54–15:55 KST, `159c2150`에서 추출한 브라우저 앱을 Mac의 헤드리스 Chromium 151에서 실행했다. 장치 모드는 `fake`이며 카메라·모델·풀이 전송은 합성 검사 환경이다. 화면 크기는 표기한 작은 화면을 제외하고 1280×800이다. PNG 경로는 이 Mac의 공유 발표 작업 폴더를 가리킨다. [캡처 시각·크기·SHA-256](../../../../outputs/presentation-20261202/handoff/I6/baseline-159c2150/manifest.json)

- [홈 · 치이카와](../../../../outputs/presentation-20261202/handoff/I6/baseline-159c2150/original-1280x800-home.png)
- [우사기 · 사이드 채팅](../../../../outputs/presentation-20261202/handoff/I6/baseline-159c2150/original-1280x800-chat-usagi.png)
- [치이카와 · 사이드 채팅](../../../../outputs/presentation-20261202/handoff/I6/baseline-159c2150/original-1280x800-chat-chiikawa.png)
- [하치와레 · 사이드 채팅](../../../../outputs/presentation-20261202/handoff/I6/baseline-159c2150/original-1280x800-chat-hachiware.png)
- [작은 화면 · 우사기와 채팅](../../../../outputs/presentation-20261202/handoff/I6/baseline-159c2150/original-390x700-chat-usagi.png) · 390×700
- [문제 모드 · 우사기](../../../../outputs/presentation-20261202/handoff/I6/baseline-159c2150/original-study-usagi.png)
- [피아노 · 우사기](../../../../outputs/presentation-20261202/handoff/I6/baseline-159c2150/original-keypad-usagi.png)
- [겨울 나무 · 하치와레](../../../../outputs/presentation-20261202/handoff/I6/baseline-159c2150/original-1280x800-winter-evergreen-hachiware.png)
- [스노우볼 · 치이카와](../../../../outputs/presentation-20261202/handoff/I6/baseline-159c2150/original-1280x800-winter-tree-chiikawa.png)

## 기록이 있는 Pi 5 실증

기존 통합 검증의 **해당 실행 조건**과 함께 인용한다. 최신 후속 후보의 날짜는 2026-11-29 KST이며 해당 절은 분 단위 시각을 기록하지 않았다. [현장 측정과 후속 수용 검사](../../desk_mate_integration/VALIDATION.md)

| 인용 가능한 관측 | 실행 조건 |
|---|---|
| 1280×800 HDMI에서 우사기, 자동 저녁 배경과 전체 도크가 표시됐고 ADC 원시값 487/1023을 관측했다. | `159c2150`의 후속 수용 기록. 실제 Pi 5 및 HDMI, 실 ADC. 487은 상대 밝기 %나 lux로 환산하지 않은 원시값이다. |
| 로컬 한국어 일반 질문 한 건이 HTTP 200과 50자 응답을 반환했다. | 2026-11-29 기록의 첫 통합 후보. Pi 5, 루프백 llama.cpp, Qwen3-1.7B, 합성 질문. |
| C920 미리보기에서 JPEG 141,007바이트를 받고 닫았다. 파일 저장과 외부 전송은 각각 0건이었다. | 같은 첫 통합 후보, Pi 5의 실제 C920 USB 카메라. |
| 검증된 원작자 ZIP을 지정한 웹 Python 검사 69개가 통과했다. 브라우저에서 원본 3종 × 겨울 2종 × 뷰포트 3종을 확인했다. | `159c2150`의 후속 수용 기록. 69개는 Windows와 Pi 5에서 각각 통과했다. 18개 배치 조합은 Windows Chrome의 합성 장치 브라우저 검사다. |
| 기존 ReferenceView HTTP 렌더와 통합 웹이 각각 143프레임을 그렸다. 실행 시간은 25.10초와 25.16초였다. | 첫 통합 후보, Pi 5 헤드리스 Chromium 소프트웨어 렌더, 1280×800, 치이카와·다락방. HDMI 재생 성능 설명에는 위의 HDMI 표시 관측을 사용한다. |

## 앞선 물리 화면과 동작 영상

| 자료 | 캡션에 넣을 출처 |
|---|---|
| [Pi HDMI 3종 화면](../../../../pocket-pi-reference-20261125/three-pi-verification/panels-3d04abe7d263/originals-hdmi.png) | 2026-11-26 KST, `3d04abe7` Tk 후보, Pi 5 HDMI에서 확보한 원본 ASCII 3종 자료. [검증 기록](../../../../pocket-pi-reference-20261125/검증결과.md) |
| [HDMI 동작 영상 18.92초](../../../../pocket-pi-reference-20261125/three-pi-verification/final-3d04abe7d263-01/film-verified/three-originals-loop.mp4) | 2026-11-26 04:39:52 KST, `3d04abe7` Tk 후보, Pi 5 Wayland 1280×800 출력. 치이카와 루프 경계와 캐릭터 메뉴. [캡처 기록](../../../../pocket-pi-reference-20261125/three-pi-verification/final-3d04abe7d263-01/film-verified/result.json) |
| 회로 구성도용 출처 | 기존 실행 문서의 실배선 예시와 기준의 핀 정의를 사용한다. C920은 USB, 화면은 HDMI, MCP3008은 SPI, OLED는 I²C, DHT11과 버튼은 GPIO다. [실행 프로필](../../desk_mate_integration/RUNBOOK.md) · [핀 정의](../../../software/pocket_pi/web/hardware/profile.py) |

## 개선 후보의 웹 조작 화면

2026-12-01 16:07 KST, `79ede7e1a5b4a6fcc5338858e94512d3d1a78b42`의 Mac Chromium 151에서 캡처했다. 모의 장치 API를 통해 Y축과 버튼을 입력했다. 긴 누름으로 메뉴를 열고 Y축으로 집중 시간을 선택한 뒤 짧은 누름으로 열었다. 타이머 설정 화면은 Y축 위 방향을 한 번 입력해 5분에서 6분으로 조정한 상태다. [개선 화면의 코드·시각·검사 기록](captures/manifest.json)

- [집중 시간이 선택된 빠른 메뉴](captures/joystick-menu.png)
- [6분으로 조정한 카운트다운](captures/joystick-timer.png)
