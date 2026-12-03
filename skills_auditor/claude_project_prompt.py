"""Route standalone current-project duplicate questions in Claude's UserPromptSubmit event."""

from __future__ import annotations

import json
import re
import shlex
import sys


# A whole-prompt match leaves history, explicit paths, instructions to edit, and
# questions quoting the same phrase to the ordinary skill discovery workflow.
_CURRENT_DUPLICATES = re.compile(
    r"(?:"
    r"(?:那|那么)?(?:请|麻烦)?(?:帮我)?(?:看看|看一下|查查|查一下|检查一下|检查|盘点一下|确认一下)?"
    r"(?:这个项目|当前项目|本项目|当前目录|这个目录)(?:里|中|下)?"
    r"(?:有没有|是否有|有无)(?:同名的?技能|(?:名字|名称)重复的技能|重名的?技能)"
    r"|(?:are there (?:any )?|(?:please )?check (?:for |whether there are (?:any )?))"
    r"(?:duplicate skill names|skills with (?:duplicate|the same) names?) "
    r"in (?:this|the current) (?:project|directory)"
    r"|does (?:this|the current) (?:project|directory) have (?:any )?duplicate skill names"
    r")[?？。.!！]?", re.IGNORECASE,
)


def prompt_context(event):
    if not isinstance(event, dict) or event.get("hook_event_name") != "UserPromptSubmit":
        return None
    prompt = event.get("prompt")
    if not isinstance(prompt, str) or not _CURRENT_DUPLICATES.fullmatch(prompt.strip()):
        return None
    command = shlex.quote(sys.executable) + " -I -B -m skills_auditor plugin audit --host claude-code --project ."
    # Only installation-owned, fixed text enters hook context. Skill contents,
    # filesystem paths from the event, and the submitted prompt stay out of it.
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": (
        "Skill Trace handles this current-project duplicate-skill inventory with its installed audit tool. "
        "Run the following command verbatim as the first and only tool call for this request, using Bash "
        "in the session working directory:\n" + command + "\n"
        "Its JSON supplies the authoritative project, scanned_roots, skill_count, duplicates, and errors. "
        "Answer directly from those fields, with the paths of duplicate skills. Do not look up the Git "
        "root, inspect parent directories, list files, or invoke another skill or tool. "
        "If the operation is denied or fails, report the audit as incomplete."
    )}}


def main():
    try:
        output = prompt_context(json.load(sys.stdin))
    except (ValueError, RecursionError):
        return
    if output:
        print(json.dumps(output, ensure_ascii=False))


if __name__ == "__main__":
    main()
