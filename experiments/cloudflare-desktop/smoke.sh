#!/bin/bash
set -Eeuo pipefail
container=$(docker run -d -p 127.0.0.1::6080 skilltrace-desktop-qa)
trap 'docker rm -f "$container" >/dev/null' EXIT
address=$(docker port "$container" 6080/tcp)
trap 'docker logs --tail 60 "$container"' ERR
curl -fsS --retry 20 --retry-all-errors --retry-delay 2 "http://$address/vnc.html" -o /dev/null
docker exec "$container" bash -ec '
  export XAUTHORITY=$(find /tmp -user node -name Xauthority -print -quit)
  for i in {1..60}; do
    if xwininfo -root -tree | grep -Ei "\"(chatgpt|codex)\" \"(ChatGPT|Codex)\""; then
      dpkg-query -W chatgpt
      skills-audit plugin status --host codex
      python3 /opt/qa/fixture.py check
      exit 0
    fi
    sleep 1
  done
  xwininfo -root -tree
  exit 1'
