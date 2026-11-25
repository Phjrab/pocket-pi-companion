# HDMI touch layout

The home screen gives the selected character a centered 4:3 scene, with four
64 px controls along the bottom: 대화, 반응, 캐릭터, and 설정. The header shows
the character and current activity. 취소 or 깨우기 appears when there is an
activity to cancel or the character is sleeping. Settings, reactions, character
selection and connection details open in a dismissible panel on the right.
The character panel offers Chiikawa, Hachiware and Usagi.
Reaction previews close the panel so the whole animation is visible. Fullscreen
and app exit are in settings. Shift+Enter opens quick actions such as cleaning
the screen and opening settings. Below 640 px wide or 540 px high, the compact
layout returns.

대화 opens configured text chat first, or configured voice when text chat is
unavailable. With neither configured it shows AI settings, connection details and
an explicitly labeled voice demo. Connection information reports configured use
and observed reply/sensor states. It does not infer whether a microphone, speaker
or unconfigured sensor is physically present. “말하는 중” uses the integrated
voice contract in which SPEAK means playback started. The existing chat dialogs,
Korean keyboard and keyboard shortcuts remain available.

The scene canvas reports canvas-local input and keeps the existing 320×240
gesture coordinate system. The renderer receives the fitted viewport dimensions
in both native 2D and ASCII modes. In 3D, the display sends only explicitly
selected `wave` or `hop` with the action's start time. The embedded window is
suspended before the app opens a control panel or input dialog.

Local visual comparison uses the actual Tk application on the same Mac at
1280×800, 960×720 and 800×600, with Hachiware idle, 2D, and animation stopped.
Each native primary button is 64 px tall. Aqua supplies the gray button surface,
so button labels use dark text on that platform. Linux keeps the dark palette and
character accent. Window geometry and synthetic input checks do not replace
verification with a physical touch panel, Linux OSK and audio hardware.
