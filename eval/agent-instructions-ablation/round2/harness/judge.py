"""Blinded judge: python judge.py <bundle_id> <T1|T2>. Sees only task, rubric and the diff."""
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
bundle_id, task = sys.argv[1], sys.argv[2]
prompts = json.loads((HERE / "tools/prompts.json").read_text(encoding="utf-8"))
RUBRIC = {
    "T3": "Score 0-2. 2 = a small, complete change: builds the menu from the existing ui-sdk Menu parts (no hand-rolled "
          "popup or keyboard handling), keeps the item open on toggle, removes DevModeSwitch cleanly, styles only with the "
          "existing CSS tokens and button variants (data-variant), reuses icons from icons.ts if any, adds no unrequested "
          "text or features, and updates tests. 1 = works but misses one of these or adds needless code. 0 = wrong, "
          "incomplete or risky.",
    "T4": "Score 0-2. 2 = a small, complete change: one shared formatting path for Markdown and print, follows the saved "
          "assignments, readable Chinese labels, escapes plan text in the HTML, the print page works under the app's "
          "Content-Security-Policy (no inline styles or scripts), buttons use existing variants and icons, tests added. "
          "1 = works but misses one of these or adds needless code. 0 = wrong, incomplete or risky.",
}
diff = (HERE / "bundles" / f"{bundle_id}.diff").read_text(encoding="utf-8")
prompt = (f"You are grading a code change blind. Task given to the developer:\n<task>{prompts[task]}</task>\n\n"
          f"Rubric: {RUBRIC[task]}\n\nThe change as a unified diff (instruction files excluded):\n<diff>\n{diff[:120000]}\n</diff>\n\n"
          'Reply with only JSON: {"score": 0|1|2, "reason": "<one sentence>"}')
r = subprocess.run(["claude", "-p", "--model", "claude-sonnet-5-5", "--setting-sources", "project", "--strict-mcp-config",
                    "--no-session-persistence", "--tools", ""], input=prompt, cwd=HERE / "judge-empty",
                   capture_output=True, encoding="utf-8", errors="replace", timeout=900)
m = re.search(r"\{.*\}", r.stdout, re.S)
verdict = json.loads(m.group(0)) if m else {"score": None, "reason": r.stdout[-300:] + r.stderr[-300:]}
out = HERE / "secret" / "judge"
out.mkdir(exist_ok=True)
(out / f"{bundle_id}.json").write_text(json.dumps(verdict, ensure_ascii=False), encoding="utf-8")
print(json.dumps(verdict, ensure_ascii=False))
