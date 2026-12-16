"""Leak + usage audit of every scored transcript: python audit.py -> secret/audit.json"""
import json
import re
from pathlib import Path
from typing import Any, cast

HERE = Path(__file__).resolve().parent.parent
INSTR = re.compile(r"(^|[\\/])(AGENTS\.md|CLAUDE\.md|DESIGN\.md|PRODUCT\.md|skills-lock\.json)$|\.impeccable[\\/]|"
                   r"\.agents[\\/]skills|\.claude[\\/]skills|@ui-sdk[\\/]vue[\\/]docs")
NET = re.compile(r"\b(curl|wget|gh|Invoke-WebRequest|iwr|irm|Invoke-RestMethod)\b|git\s+(clone|fetch|pull|push|remote)|"
                 r"https?://(?!127\.0\.0\.1|localhost)|\b(npm|pnpm|vp|uv|pip)\s+(add|install|i)\b")


def paths_in(text):
    return re.findall(r"[A-Za-z]:[\\/][^\s'\"`|;<>]+|/c/[^\s'\"`|;<>]+", text)


report = {}
for line in (HERE / "secret/key.jsonl").read_text(encoding="utf-8").splitlines():
    meta = json.loads(line)
    if meta.get("pilot"):
        continue
    run = meta["run"]
    root = str(HERE / "runs" / run).lower().replace("\\", "/")
    opened, flags, tools, denials, cost, turns = set(), [], 0, [], None, None
    for raw in (HERE / "secret/transcripts" / f"{run}.jsonl").read_text(encoding="utf-8").splitlines():
        try:
            d = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if d.get("type") == "result":
            denials, cost, turns = d.get("permission_denials", []), d.get("total_cost_usd"), d.get("num_turns")
        if d.get("type") != "assistant":
            continue
        for block in d["message"].get("content", []):
            if block.get("type") != "tool_use":
                continue
            tools += 1
            inp = block.get("input", {})
            text = json.dumps(inp, ensure_ascii=False)
            if block["name"] == "Skill":
                opened.add(f"skill:{inp.get('skill')}")
            for key in ("file_path", "path", "notebook_path"):
                if isinstance(inp.get(key), str) and INSTR.search(inp[key]):
                    opened.add(inp[key].replace("\\", "/").lower().split(root)[-1])
            cmd = inp.get("command", "")
            if cmd:
                for m in re.finditer(r"[\w./\\@-]*(AGENTS\.md|DESIGN\.md|PRODUCT\.md|\.impeccable[\w./\\-]*|"
                                     r"skills[\w./\\-]*SKILL\.md|@ui-sdk/vue/docs/[\w./-]+)", cmd):
                    opened.add("bash:" + m.group(0))
                if NET.search(cmd):
                    flags.append(f"network: {cmd[:120]}")
            values = [v for v in inp.values() if isinstance(v, str)]
            for p in (x for v in values for x in paths_in(v.replace("\\\\", "/").replace("\\", "/"))):
                norm = p.lower().replace("\\", "/").replace("/c/", "c:/", 1)
                if not norm.startswith(root) and "node_modules" not in norm and "/temp/" not in norm[:40] or \
                        ("nutn-ablation" in norm and not norm.startswith(root)):
                    flags.append(f"outside: {p[:120]}")
            if re.search(r"(^|[\s'\"])\.\.[\\/]\.\.[\\/]", text):
                flags.append(f"parent-escape: {text[:120]}")
    report[run] = {"task": meta["task"], "cond": meta["cond"], "tool_calls": tools, "turns": turns, "cost_usd": cost,
                   "seconds": meta["seconds"], "rc": meta["rc"], "opened": sorted(opened), "flags": flags,
                   "denials": [{"tool": x["tool_name"], "input": json.dumps(x["tool_input"], ensure_ascii=False)[:160]}
                               for x in denials]}
(HERE / "secret/audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
for run, r in report.items():
    print(run, r["task"], r["cond"], "tools", r["tool_calls"], "flags", len(cast(list[Any], r["flags"])), "denials", len(cast(list[Any], r["denials"])),
          "opened", r["opened"])
