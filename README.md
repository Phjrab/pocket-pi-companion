# Pocket Pi Companion

A local-first Raspberry Pi companion prototype with original-source character images, voice integration interfaces and custom hardware.

현재 개발 방향은 **라즈베리파이 5 + Raspberry Pi OS 64비트 + 외부 HDMI 디스플레이 + 빵판 회로**입니다. PCB 제작은 진행하지 않으며, 센서는 보유 부품 확인 후 선택적으로 연결합니다.

시작: [HDMI·빵판 실행 안내](software/docs/HDMI_BREADBOARD.md). 기존 REV E PCB/SPI 자료는 과거 설계 기록으로 보존합니다.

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
| Software | [MVP and quick start](software/README.md) | HDMI/optional-peripheral VM implementation; see latest verification report; actual Pi/audio/models unvalidated |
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

This repository is private at the owner’s request. Original-source character assets and provenance are in [software/assets/private_characters](software/assets/private_characters). These copyrighted materials are not relicensed by this project. Do not make this repository public or redistribute those assets without checking the applicable rights. Run the app with `--assets assets/private_characters` from `software/`.
