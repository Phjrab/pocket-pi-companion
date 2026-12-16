# C4. REV E 레거시 분리 (선택)

`software/docs/SENSOR_USAGE.md`(#5)의 분리안 1단계만 진행한다. **삭제하지 않는다.**
이 지시서는 사람이 Codex에 넘길 때만 진행한다. 넘기지 않으면 건너뛴다.

```
브랜치 chore/legacy-rev-e (C1~C3 병합 후의 integrate/desk-mate-web-20261129).

배경: 배포 경로는 pocket_pi/web/hardware/ 이다.
pocket_pi/hardware.py 와 software/docs/HARDWARE.md 는 REV E(SPI LCD, 터치, I2S 마이크/스피커, ADXL345, BH1750) 레거시이고,
Tk 앱 pocket_pi/app.py 와 일부 테스트만 사용한다.

할 일:
1. 레거시 전용 모듈을 pocket_pi/legacy_rev_e/ 로 옮긴다.
   - 웹 경로와 공유하는 것(예: SENSOR_INTENTS)은 옮기지 않고, 공유 지점을 목록으로 만든다.
   - 기존 import 경로에는 DeprecationWarning을 내는 얇은 재수출(shim)을 남겨 Tk 앱과 테스트가 그대로 동작하게 한다.
2. software/docs/HARDWARE.md 맨 위에 "REV E 레거시, 배포 경로 아님 → SENSOR_USAGE.md" 안내를 넣는다.
   hardware/rev-e/ 설계 파일은 건드리지 않는다.
3. 웹 앱(pocket_pi.web)이 legacy_rev_e 를 import하지 않는다는 것을 검사하는 테스트를 추가한다.
4. 삭제 후보 목록(파일, 테스트, 의존성)과 각각의 삭제 조건("Tk 앱을 쓰지 않기로 확정" 등)을 PR 설명에 표로 적는다. 실제 삭제는 하지 않는다.

완료 조건: 전체 Python 테스트 통과, 웹 앱 동작 변화 없음(브라우저 테스트 통과), 이동 전/후 import 그래프 요약.
```
