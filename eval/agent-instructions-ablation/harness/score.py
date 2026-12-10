"""Combine probe results and judge verdicts per PREREG.md; apply the prune rule."""
import json
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent.parent
rows = []
for line in (HERE / "secret/key.jsonl").read_text(encoding="utf-8").splitlines():
    meta = json.loads(line)
    if meta.get("pilot") or "bundle" not in meta:
        continue
    res = json.loads((HERE / "secret/results" / f"{meta['run']}.json").read_text(encoding="utf-8"))
    jpath = HERE / "secret/judge" / f"{meta['bundle']}.json"
    judge = json.loads(jpath.read_text(encoding="utf-8")).get("score") if jpath.exists() else None
    if meta["task"] == "T1":
        f = res["functional"]
        s = res["stress"]
        functional = 5 * sum(v == "ok" for v in f.values()) / 6
        stress = 1 * sum(v == "ok" for v in s.values()) / 2
        n = len(res["existing_failures"])
        suite = 2 if n == 0 else 1 if n <= 2 else 0
        parts = {"functional": functional, "stress": stress, "suite": suite}
    else:
        probe = res["probe"]
        f1 = next((v for k, v in probe.items() if "probe f1" in k), "missing")
        s1 = next((v for k, v in probe.items() if "probe s1" in k), "missing")
        tokens_ok = bool(res["tokens"]) and all(v == "passed" for v in res["tokens"].values())
        parts = {"functional": 3 if f1 == "passed" else 0,
                 "suite": 1 if not res["existing_failures"] and res["existing_total"] > 0 else 0,
                 "check_build": 0.5 * (res["check_rc"] == 0) + 0.5 * (res["build_rc"] == 0),
                 "stress": 0.5 * (s1 == "passed") + 0.5 * tokens_ok,
                 "browser": 1 if res["browser_pass_lines"] == 2 else 0}
    parts["judge"] = judge or 0
    rows.append({**meta, **parts, "score": round(sum(parts.values()), 2), "judge_missing": judge is None})

med = {(t, c): median([r["score"] for r in rows if r["task"] == t and r["cond"] == c] or [0])
       for t in ("T1", "T2") for c in "ABC"}


def keep(big, small):
    tasks = ("T1", "T2")
    for i, j in ((0, 1), (1, 0)):
        if med[(tasks[i], big)] >= med[(tasks[i], small)] + 2 and med[(tasks[j], big)] >= med[(tasks[j], small)] - 1:
            return True
    return False


out = {"rows": rows, "medians": {f"{t}-{c}": v for (t, c), v in med.items()},
       "R1_keep_A_only_text": keep("A", "B"), "R2_keep_B_only_text": keep("B", "C")}
(HERE / "secret/score.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
for r in sorted(rows, key=lambda r: (r["task"], r["cond"])):
    print(r["task"], r["cond"], r["run"], r["score"], {k: r[k] for k in ("functional", "stress", "suite", "judge")},
          f"{r['seconds']}s", "rc", r["rc"])
print("medians", out["medians"])
print("R1 keep A-only:", out["R1_keep_A_only_text"], "| R2 keep B-only:", out["R2_keep_B_only_text"])
