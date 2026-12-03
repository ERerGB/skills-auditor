"""Create Mac desktop launchers for the installed #36 candidate and its test projects."""

from __future__ import annotations

import argparse
from pathlib import Path
import shlex
from urllib.parse import quote, urlencode

QUESTION = "看看这个项目里有没有同名技能"
MENTION = "[@Skill Trace](plugin://skill-trace@skills-auditor-local)"


def chat_link(prompt, project):
    query = urlencode({"prompt": prompt, "path": str(project)}, quote_via=quote)
    return f"codex://new?{query}"


def launcher(output, label, commands):
    body = "#!/bin/sh\nset -eu\n" + "\n".join(shlex.join(command) for command in commands) + "\n"
    path = output / (label + ".command")
    if path.exists() and path.read_text() != body:
        raise FileExistsError(f"Different launcher already exists: {path}")
    path.write_text(body)
    path.chmod(0o700)


def create(area, case):
    area = area.resolve(strict=True)
    codex = (area / "codex-sample" / case).resolve(strict=True)
    cursor = (area / "cursor-sample" / case).resolve(strict=True)
    profile = (area / "codex-home").resolve(strict=True)
    if not all(p.is_dir() for p in (profile, codex, cursor)):
        raise ValueError("Expected an isolated profile and two fixture directories")
    output = area / "desktop" / case
    output.mkdir(parents=True, exist_ok=True)
    controller = area / "desktop-control"
    controller.mkdir(exist_ok=True)
    chat_app = "/Applications/ChatGPT.app"
    candidate_link = chat_link(f"{MENTION} {QUESTION}", codex)
    launcher(output, "ChatGPT 项目审计", [[
        "/usr/bin/open", "-n", "-a", chat_app, "--env", f"CODEX_HOME={profile}",
        "--env", f"XDG_DATA_HOME={area / 'data'}", "--env", "SKILLS_AUDITOR_SKILL_TRACE=0",
        candidate_link, "--args", f"--user-data-dir={area / 'desktop-profile'}",
    ]])
    editor = "/Applications/Cursor.app/Contents/Resources/app/bin/cursor"
    cursor_link = "cursor://anysphere.cursor-deeplink/prompt?" + urlencode(
        {"text": f"@SkillTrace {QUESTION}"}, quote_via=quote)
    launcher(output, "Cursor 项目审计", [
        [editor, "--reuse-window", str(cursor)],
        ["/usr/bin/open", "-a", "/Applications/Cursor.app", cursor_link],
    ])
    task = (f"[@Computer Use](plugin://computer-use@openai-bundled) "
            f"在 Cursor 编辑器打开的项目 {cursor} 内验收 Skill Trace。"
            f"确认当前窗口的工作区路径，在插件入口提交「{QUESTION}」。"
            "记录实际选择的入口、加载的技能、项目路径和回复。权限提示交给用户确认。")
    launcher(output, "通过 Computer Use 验 Cursor", [
        [editor, "--reuse-window", str(cursor)],
        ["/usr/bin/open", "-a", chat_app, chat_link(task, controller)],
    ])
    print(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("area", type=Path, help="Candidate profile and fixture directory on the Mac")
    parser.add_argument("--case", choices=("parent", "parent/frontend", "independent"), default="parent/frontend")
    args = parser.parse_args()
    create(args.area, args.case)
