# Pocket Pi Companion

치이카와·하치와레·우사기와 함께하는 비공식 개인 팬메이드 앱입니다. HDMI 터치 화면에서 캐릭터와 대화하고, 설정에서 **2D → ASCII → 3D** 표시를 바꿀 수 있습니다.

현재 개발 방향은 **라즈베리파이 5 + Raspberry Pi OS 64비트 + 외부 HDMI 디스플레이 + 빵판 회로**입니다. PCB 제작은 진행하지 않으며, 센서는 보유 부품 확인 후 선택적으로 연결합니다.

기존 설치와 함께 둔 이번 버전은 바탕화면의 **Pocket Pi (후보)**로 시작합니다. 일반 설치의 바로가기 이름은 **Pocket Pi**입니다. 로컬 모델을 기본으로 사용하며 외부 대화 제공자는 사용자가 키를 등록하고 직접 선택할 때 사용할 수 있습니다. 장치와 GPIO는 기본 비활성입니다. [실행 예제](software/README.md) · [HDMI·빵판 안내](software/docs/HDMI_BREADBOARD.md) · [3종 Pi 실측과 메모리 비교](software/docs/verification/THREE_ORIGINAL_FINAL_20261126.md) · [ASCII 원본 대조](software/docs/verification/ORIGINAL_ASCII_THREE_20261125.md)

ASCII 모드는 miya__dev가 배포한 원본 HTML과 JavaScript를 오프라인에서 실행합니다. 원본 ASCII의 즐겨찾기는 깜박임·점프·회전 중 선택합니다. 2D와 3D는 각 모드의 별도 로컬 자산을 사용합니다. [제작자 배포 페이지](https://miya-prompts.pages.dev/ascii-chiikawa) · [원본 설치와 실행](software/README.md#offline-original-ascii-installation) · [현행 캐릭터·모드별 동작 지원표](software/docs/CHARACTER_MOTION_SUPPORT.md)

11월 15일의 5종 검증과 초기 GLB 기반 ASCII 비교는 각 당시 버전의 기록입니다. [5종 통합 이력](software/docs/verification/FIVE_CHARACTER_INTEGRATION_20261115.md) · [11월 25일 단계별 검증](software/docs/verification/STAGE_ACCEPTANCE_20261125.md)

> **Engineering prototype, not a fabrication release.** CAD checks have passed for REV E, but physical fit, power, thermal behavior and Pi 5 full-duplex I2S are not verified. Do not manufacture or power modules solely on the basis of a zero-DRC result.

![REV E case-free assembly](hardware/rev-e/assembly/renders/01_case_free_assembled_hero.png)

## Start here

| Area | Location | Status |
|---|---|---|
| Editable KiCad schematic / PCB | [hardware/rev-e](hardware/rev-e) | Historical REV E prototype (not current build plan) |
| Shopping list / purchase links | [PURCHASE_BOM.csv](hardware/rev-e/PURCHASE_BOM.csv) · [notes](hardware/rev-e/PURCHASE_BOM_README.md) | Unknown prices, stock and fit are explicitly marked |
| FreeCAD assembly | [native FCStd](hardware/rev-e/assembly/Companion_REV_E_CaseFree_DRAFT.FCStd) | Editable nominal/reference assembly |
| Full STEP | [compressed STEP](hardware/rev-e/assembly/exports/Companion_REV_E_STEP_DRAFT.zip) | Extract before opening |
| Hardware pin contract | [PINMAP.csv](hardware/rev-e/PINMAP.csv) | REV E source mapping |
| Software | [MVP and quick start](software/README.md) | External HDMI stage and local dialogue. See the dated software verification for measured device coverage |
| Sourcing evidence | [docs/sourcing](docs/sourcing) | Dated evidence, not a live inventory promise |
| Owner-authorized conversation archive | [docs/conversation](docs/conversation) | Historical decisions, not current engineering truth |
| Superseded prototypes | [archive](archive) | Historical only; do not fabricate |

## Historical REV E architecture (superseded by HDMI + breadboard)

- Raspberry Pi 5, 8 GB; USB-C power and official active cooler.
- 2.8-inch touch SPI LCD; pixel graphics and local character interaction.
- Adafruit #3006 MAX98357A amplifier, I2S microphone, light and tilt sensing.
- Side-actuated PCB-mounted buttons; display and modules supported by the PCB, not a required case.
- Target: local ASR → local LLM → Korean TTS, without a cloud inference API. Models are separate downloads and are not bundled here.
- No official character artwork, copyrighted voice recordings or cloned voices are included in the hardware package. Software asset and voice capabilities must be checked in its own documentation.

## REV E hardware checkpoint

The carrier is **90 × 60 mm**. The nominal full assembly is about **91.2 × 73.36 × 47.19 mm**, excluding speaker wires and additional access/retention space. The outward amplifier terminal is larger than the bare carrier outline. The Pi gap is 25 mm; the LCD mating gap is provisionally 12 mm.

Recorded checks: ERC/DRC/unconnected/schematic parity errors 0; 145 physical pins matched; 42 model references resolved; nominal assembly unexpected collisions 0. The speaker terminal and some sensor/socket geometry are references or estimates, not verified exact shipped parts.

Remaining gates include actual GPIO extension and LCD engagement, manually cut socket tolerances, module retention, exact speaker terminal, boot mute and unpowered-signal leakage, full-duplex audio, supply/thermal/EMI tests. Read [hardware notes](hardware/rev-e/README.md) before ordering or assembly.

### Owner-selected purchasing links

- Amplifier: [DeviceMart listing](https://www.devicemart.co.kr/goods/view?no=15895948). Adafruit #3006 is the selected design part; this listing's current identity, price and stock could not be independently checked because the site returned HTTP 503.
- Display: [AliExpress listing](https://ko.aliexpress.com/item/1005006623369442.html). Choose **2.8-inch touch**; multiple unrelated size/options are sold on the page. Exact shipped revision is still to be checked.

No purchases or hardware deployment were performed during VM design.

## Source files and licensing

Open `hardware/rev-e/pi_companion_hat.kicad_pro` in KiCad 9. It includes local footprint/symbol/model dependencies. The FreeCAD source document and original generation scripts are retained. See [source workflow](docs/SOURCE_WORKFLOW.md) for regeneration limits and archive contents.

Third-party models and designs retain their own licenses and attribution: Adafruit Eagle/CAD, official Raspberry Pi STEP, KiCad package models and manufacturer drawings. Do not interpret this repository as relicensing all assets under one blanket license. See the source/license manifests beside each asset and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Private character assets

This repository is private at the owner’s request. The private 2D asset directory and its provenance records are under
[software/assets/private_characters](software/assets/private_characters). Pass
`--assets assets/private_characters` from `software/` to use the supported
2D characters. Install the creator's original ASCII ZIP into a separate
private directory and retain its `README.txt` credit to **miya__dev**.
It describes unofficial fan work for noncommercial use. Character rights
remain with the original rights holders. Keep the private source assets and
captures out of public releases unless you have permission to share them.
