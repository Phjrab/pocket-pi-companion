# 손 추적 브라우저 픽스처

`web_hand_model_browser.cjs`의 합성 카메라 입력에 사용한다. 두 JPEG는 저장소에서 읽고, 브라우저가 640×480 캔버스 영상으로 제스처를 만든다. 테스트 중 다운로드는 없다.

| 파일 | 출처 및 라이선스 | 변경 |
|---|---|---|
| `hand-palm.jpg` | Jiajitan, [Boys palm 手掌 手板心.png](https://commons.wikimedia.org/wiki/File:Boys_palm_%E6%89%8B%E6%8E%8C_%E6%89%8B%E6%9D%BF%E5%BF%83.png), [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) | 224×251로 축소하고 좌우 반전한 뒤 JPEG로 저장 |
| `hand-pinch.jpg` | Faceofwiki, [OK Hand Gesture.jpg](https://commons.wikimedia.org/wiki/File:OK_Hand_Gesture.jpg), [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) | 원본 4,000×3,000에서 손 영역 `(1130, 350, 1985, 1480)`을 잘라 183×242 JPEG로 저장 |

두 이미지에서 모델이 검출한 손목 위치를 맞춰 사진을 전환할 때 손바닥이 크게 튀지 않게 한다. 영상의 이동 좌표 기준은 집기 사진의 엄지·검지 끝 중점이다. 추론과 집기 판정은 앱에 포함된 MediaPipe 워커와 모델이 수행한다.
