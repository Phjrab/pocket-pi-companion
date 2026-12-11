# Pocket Pi · 미니 무대 데모

이 디렉터리는 **비공개 작업용**입니다. 외부에 재배포할 권리를 확인한 패키지가 아닙니다. 사용자가 제공한 원본 음원, 원본 GIF, 분리한 보컬과 모델 파일은 저장소에 포함하지 않았습니다.

| 파일 | 용도 |
| --- | --- |
| [하치와레 ASCII GIF](hachiware-hitorigoto-ascii-1080p.gif) | 1920×1080, 160×54 ASCII 셀. 원본 순서의 30프레임, 각 120ms, 3.6초 무한 반복. 무음. |
| [혼잣말 브라우저 미리보기](hachiware-hitorigoto-player.html) | 파일을 내려받아 브라우저에서 열고 재생. 오프라인 단독 실행. |
| [혼잣말 Pocket Pi 입력](hachiware-hitorigoto-stage.json) | 메뉴 → 음악 · 미니 무대 → 내 곡 파일 (JSON). 91.069초 부저 편곡과 ASCII 프레임. |
| [혼잣말 부저 미리듣기](hachiware-hitorigoto-buzzer-preview.mp3) | 생성한 부저 편곡만 포함. |
| [파자마 파티스 악보](pajama-parties-score.json) / [미리듣기](pajama-parties-buzzer-preview.mp3) | 219.382초 초기 자동 추출본. 혼잣말 v2의 보컬 분리 방식은 적용하지 않았습니다. |

혼잣말 v2는 [UVR MDX-Net](https://github.com/Anjok07/ultimatevocalremovergui)으로 보컬을 분리한 뒤, 피치 연속성을 이용해 단선율로 옮겼습니다. 이전 버전 대비 쉼 없이 연달아 나오는 6반음 이상 도약은 81→3회, 100ms 미만 음표는 74→2개입니다. 편곡 내부의 비교값이며 원곡 악보와 자동 대조한 정확도는 아닙니다. 브라우저 음의 시작과 끝에는 짧은 볼륨 변화를 주었습니다. 실제 GPIO 부저의 음색은 부저에 따라 달라집니다.

검증: 원본·출력 GIF 프레임 수와 유지 시간 일치, Chromium 단독 웹 플레이어 재생/정지, Pocket Pi 웹에서 JSON 불러오기/프레임 반복/정지, Python 부저 및 장치 테스트. 실제 Raspberry Pi GPIO/HDMI 환경 검증과 배포는 미실행입니다. 자세한 실행 방법은 [미니 무대 가이드](../../mini-music-stage.md)를 참고하세요.
