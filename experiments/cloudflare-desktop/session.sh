#!/bin/bash
set -eu
export XDG_RUNTIME_DIR="$(mktemp -d)"
export XAUTHORITY="$XDG_RUNTIME_DIR/Xauthority"
touch "$XAUTHORITY"
xauth add "$DISPLAY" . "$(mcookie)"
Xvfb "$DISPLAY" -screen 0 1440x900x24 -nolisten tcp -auth "$XAUTHORITY" &
for i in {1..50}; do
    if xdpyinfo >/dev/null 2>&1; then break; fi
    sleep .2
done
xdpyinfo >/dev/null
openbox &
x11vnc -display "$DISPLAY" -auth "$XAUTHORITY" -localhost -rfbport 5900 -forever -shared -nopw &
cd "$HOME/parent/frontend"
chatgpt &
client=$!
websockify --web /usr/share/novnc 6080 127.0.0.1:5900 &
gateway=$!
wait -n "$client" "$gateway"
