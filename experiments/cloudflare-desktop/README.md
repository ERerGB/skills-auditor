# Skill Trace Linux desktop acceptance

This single-user Debian 13 desktop uses the official Linux ChatGPT preview, the Codex plugin registry, and a synthetic project. Each fresh container starts with a candidate plugin already registered in the test user's home. Reconnecting while the container is running reuses its open window. A cold start discards previous desktop logins, projects and chat state on disk. Sign in to ChatGPT with a separate test identity because account history can sync across devices.

## Build and check

From the repository root, build the wheel with `python -m build`, then copy `dist/skills_auditor-0.15.0rc1-py3-none-any.whl` into this directory. The Docker build checks the SHA-256 used in the three CLI runs. From this directory run `npm ci` and `docker build --platform linux/amd64 -t skilltrace-desktop-qa .`. The latest official Linux desktop package is downloaded at build time. Record its installed version for each acceptance run.

Run `bash smoke.sh` against the locally built image to check noVNC, the native window, plugin registration and the unchanged fixture without a login. For interactive use, run `docker run --rm -p 127.0.0.1:6080:6080 skilltrace-desktop-qa` and open `http://127.0.0.1:6080/vnc.html`. Remote access uses the Worker. Raw VNC listens on loopback inside the container.

## Cloudflare setup

Use the SkillTrace account. Provision a self-hosted Access application for the exact production hostname, with one Allow policy matching the connected tester's exact email. Configure a login method that verifies that email. Verify the policy and its audience tag. Configure the Worker's private bindings `ACCESS_ISSUER` (the team's HTTPS origin), `ACCESS_AUD` and `ACCESS_EMAIL`. The checked-in configuration leaves workers.dev and preview URLs disabled. Stage using `npx wrangler deploy` from this directory with the selected account and a Docker builder. Enable only the protected production hostname after Access is ready. Confirm that an unsigned request to both the page and WebSocket path is redirected to Access or denied, then sign in and open the desktop. The Worker also checks the signed identity before contacting the container. Desktop compute uses the account's Containers plan, with one standard-2 instance and a 15-minute idle setting.

## Desktop acceptance

1. In the open ChatGPT window, sign in to the dedicated test account. Open the Codex workspace at `/home/node/parent/frontend`. Select Skill Trace from the plugin selector and enter **看看这个项目里有没有同名技能**.
2. Record the visible answer and the run's tool details, including the bundled manual or executable used, project path and scanned roots. Expect `child-review` at `.agents/skills/review-one/SKILL.md` and `.agents/skills/review-two/SKILL.md`. The parent also contains duplicates named `parent-only`, outside the selected scope.
3. In a terminal on that desktop, run `python3 /opt/qa/fixture.py check`. It compares the parent tree (including the selected project) against its pre-session paths, modes, symlinks and file hashes. Record the result, plugin source, and app version from `dpkg-query -W chatgpt` before disconnecting. Keep any login details out of the evidence.
