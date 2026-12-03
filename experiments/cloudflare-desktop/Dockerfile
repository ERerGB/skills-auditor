FROM node:24-trixie-slim
ARG DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates curl dbus-x11 firefox-esr fonts-noto-cjk git gnome-keyring \
    novnc openbox python3-venv websockify x11-utils x11vnc xauth xdg-utils xterm xvfb \
    && curl -fLSs --retry 3 https://persistent.oaistatic.com/codex-app-prod/linux/deb/latest/chatgpt_amd64.deb -o /tmp/chatgpt.deb \
    && apt-get install -y --no-install-recommends /tmp/chatgpt.deb \
    && dpkg-query -W chatgpt && rm /tmp/chatgpt.deb && rm -rf /var/lib/apt/lists/*
RUN npm install --global @openai/codex@0.170.0 && codex --version
COPY skills_auditor-0.15.0rc1-py3-none-any.whl /tmp/
RUN cd /tmp && echo 'f05436160927336a838544e975a7d4c46f25b392c98f3136c9ea4d6f2c7c455f  skills_auditor-0.15.0rc1-py3-none-any.whl' | sha256sum -c - \
    && python3 -m venv /opt/auditor && /opt/auditor/bin/pip install --no-cache-dir /tmp/*.whl
COPY session.sh fixture.py /opt/qa/
USER node
ENV PATH="/opt/auditor/bin:${PATH}" DISPLAY=:1 SKILLS_AUDITOR_SKILL_TRACE=0
WORKDIR /home/node
RUN skills-audit plugin deploy --host codex && python3 /opt/qa/fixture.py create
EXPOSE 6080
CMD ["dbus-run-session", "--", "bash", "/opt/qa/session.sh"]
