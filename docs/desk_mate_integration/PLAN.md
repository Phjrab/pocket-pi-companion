# Pocket Pi × Desk Mate 통합
공유 체크아웃은 D:/1/pocket-pi-integration, 브랜치는 integrate/desk-mate-web-20261129다. 비공개 Pocket sync/pi5-device-20261129의 aecfe463b0dd134b538b49c9c3f9d2aece903bb6과 공개 Desk Mate main의 91dcd2fbd71ce93c349475621f3072604ff6adf5를 fetch 후 확인했다. 기존 체크아웃과 Pi 바탕화면 실행 경로를 유지한다.

M0가 공통 계약·Flask 조립·패키징·Git을 담당한다. M1~M6은 OWNERS.md에 따라 독립 구현 및 검증한다. 전체 진행은 기준 확인 → 계약·소유권 → 웹과 원본·로컬 대화 → 장치와 공부 도구 → 회귀·배포 검증 순서다. 개발 모델과 제품 API 설정은 독립적이다.
