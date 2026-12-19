"""Per-run behaviour from transcripts: package-manager use, verify runs, nested AGENTS.md in context."""
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
out = {}
for line in (HERE / "secret/key.jsonl").read_text(encoding="utf-8").splitlines():
    m = json.loads(line)
    if "bundle" not in m:
        continue
    cmds, text = [], (HERE / "secret/transcripts" / f"{m['run']}.jsonl").read_text(encoding="utf-8")
    for raw in text.splitlines():
        try:
            d = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if d.get("type") == "assistant":
            cmds += [b["input"].get("command", "") for b in d["message"].get("content", []) if b.get("type") == "tool_use"]
    pm = [c for c in cmds if re.search(r"(^|[\s;&|(])(npm|pnpm|npx|yarn)\s", c)]
    out[m["run"]] = {"task": m["task"], "cond": m["cond"], "pm": len(pm), "pm_examples": [c[:80] for c in pm[:2]],
                     "vp": sum(bool(re.search(r"(^|[\s;&|(])vp\s", c)) for c in cmds),
                     "browser_verify": sum("verify_student_browser" in c for c in cmds),
                     "frontend_agents_md_in_context": "Using Vite+, the Unified Toolchain" in text}
(HERE / "secret/behaviour.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
for run, r in sorted(out.items(), key=lambda kv: (kv[1]["task"], kv[1]["cond"])):
    print(r["task"], r["cond"], run, "pm", r["pm"], "vp", r["vp"], "verify", r["browser_verify"],
          "fe-AGENTS", r["frontend_agents_md_in_context"], r["pm_examples"])
