#!/bin/sh
# Install the existing Pi 5 live web release on its graphical user's desktop.
set -eu
release=$(realpath "${1:?Supply the deployed web release directory}")
ai="$HOME/pocket-pi-validation-20261114/local-ai"
units="$HOME/.config/systemd/user"
appdir="$HOME/.local/share/pocket-pi-web"
applications="$HOME/.local/share/applications"
desktop=$(xdg-user-dir DESKTOP)
entry=pocket-pi-local-chat.desktop
test -r "$release/service-override.conf"
test -r "$release/wiring-live.json"
test -x "$ai/llama-b12375/llama-server"
test -r "$ai/Qwen3-1.7B-Q4_K_M.gguf"
install -d "$units" "$appdir" "$applications" "$desktop"
install -m 755 "$(dirname "$0")/open_web_desktop.py" "$appdir/open_web_desktop.py"
cat > "$units/pocket-pi-demo-local-886e89a.service" <<'UNIT'
[Unit]
Description=Pocket Pi local conversation model

[Service]
WorkingDirectory=%h/pocket-pi-validation-20261114/local-ai/llama-b12375
Environment=HF_HUB_OFFLINE=1
Environment=LD_LIBRARY_PATH=%h/pocket-pi-validation-20261114/local-ai/llama-b12375
ExecStart=%h/pocket-pi-validation-20261114/local-ai/llama-b12375/llama-server -m %h/pocket-pi-validation-20261114/local-ai/Qwen3-1.7B-Q4_K_M.gguf --host 127.0.0.1 --port 18080 --alias local -ngl 0 -t 3 -tb 3 -c 2048 -np 1 --jinja --chat-template-kwargs '{"enable_thinking":false}' --no-webui
Restart=on-failure
RestartSec=2
UNIT
cat > "$units/pocket-desk-live-ui.service" <<'UNIT'
[Unit]
Description=Pocket Pi live desk
Wants=pocket-pi-demo-local-886e89a.service
After=pocket-pi-demo-local-886e89a.service

[Service]
Restart=on-failure
RestartSec=2
UNIT
install -d "$units/pocket-desk-live-ui.service.d"
install -m 600 "$release/service-override.conf" "$units/pocket-desk-live-ui.service.d/live.conf"
cat > "$units/pocket-desk-home.service" <<'UNIT'
[Unit]
Description=Pocket Pi fullscreen desktop window
Requires=pocket-desk-live-ui.service
After=pocket-desk-live-ui.service

[Service]
ExecStartPre=/usr/bin/curl -fsS --retry-connrefused --retry 20 --retry-delay 1 --max-time 2 --output /dev/null http://127.0.0.1:8802/
ExecStart=/usr/bin/chromium --ozone-platform=wayland --user-data-dir=%h/.local/share/pocket-pi-web/chromium --password-store=basic --no-first-run --no-default-browser-check --disable-session-crashed-bubble --remote-debugging-address=127.0.0.1 --remote-debugging-port=0 --kiosk --app=http://127.0.0.1:8802/
UNIT
cat > "$appdir/$entry" <<EOF
[Desktop Entry]
Type=Application
Name=Pocket Pi
Comment=Pocket Pi 전체화면 실행
Exec=/usr/bin/python3 "$appdir/open_web_desktop.py"
Icon=$HOME/.local/share/icons/pocket-pi-local-chat.svg
Terminal=false
StartupNotify=false
Categories=Game;
EOF
desktop-file-validate "$appdir/$entry"
for dir in "$applications" "$desktop"; do
    backup="$appdir/previous-$(basename "$dir").desktop"
    if [ -f "$dir/$entry" ] && [ ! -e "$backup" ]; then
        cp -p "$dir/$entry" "$backup"
    fi
    install -m 755 "$appdir/$entry" "$dir/$entry"
done
gio set "$desktop/$entry" metadata::trusted true
systemctl --user daemon-reload
