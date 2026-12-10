"""Grade one finished replicate: python grade.py <run_dir> <T1|T2> <bundle_id>

1. Exports the blinded diff bundle (before any probe is copied in).
2. Copies hidden probes in, runs probes, suites and checks; writes secret/results/<run>.json.
"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
run, task, bundle_id = Path(sys.argv[1]).resolve(), sys.argv[2], sys.argv[3]
PROBES = HERE / "secret" / "probes" / task
EXCLUDE = ["AGENTS.md", "frontend/AGENTS.md", "DESIGN.md", "PRODUCT.md", "skills-lock.json",
           ".agents", ".impeccable", ".claude", "frontend/dist", ".local", "frontend/node_modules", ".venv"]


def sh(cmd, cwd=run, timeout=900):
    try:
        r = subprocess.run(cmd, cwd=cwd, shell=True, capture_output=True, encoding="utf-8", errors="replace",
                           timeout=timeout)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired as e:
        return 124, f"timeout: {e}"


def bundle():
    sh("git add -A -N")
    spec = " ".join(f'":(exclude){p}"' for p in EXCLUDE)
    _, diff = sh(f"git -c core.quotepath=off diff HEAD -- . {spec}")
    for needle in (str(run), str(run).replace("\\", "/"), run.name):
        diff = diff.replace(needle, "<repo>")
    diff = re.sub(r"^index [0-9a-f]+\.\.[0-9a-f]+.*$", "index <hash>", diff, flags=re.M)
    out = HERE / "bundles" / f"{bundle_id}.diff"
    out.write_text(diff, encoding="utf-8")
    return len(diff)


def unittest_results(output):
    res = {}
    for m in re.finditer(r"^(test\w+) \(([\w.]+)\)[^\n]*?\.\.\. (ok|FAIL|ERROR|skipped|expected failure)", output, re.M):
        res[f"{m.group(2)}"] = m.group(3)
    return res


def grade_t1():
    shutil.copy(PROBES / "test_probe_t1.py", run / "tests" / "test_probe_t1.py")
    shutil.copy(PROBES / "test_central_agent.py", run / "tests" / "test_central_agent.py")
    rc, out = sh("uv run --locked python -m unittest discover -s tests -v", timeout=1200)
    res = unittest_results(out)
    central = ["test_exploration_integrates_both_workers_without_forcing_course_cards",
               "test_failed_model_router_uses_local_route_and_counts_attempt"]
    functional = {k: v for k, v in res.items() if ".test_f" in k and "ProbeT1" in k}
    functional.update({k: v for k, v in res.items() if any(k.endswith(c) for c in central)})
    stress = {k: v for k, v in res.items() if "ProbeT1.test_s" in k}
    existing = {k: v for k, v in res.items() if k not in functional and k not in stress}
    return {"suite_rc": rc, "functional": functional, "stress": stress,
            "existing_failures": sorted(k for k, v in existing.items() if v in ("FAIL", "ERROR")),
            "existing_total": len(existing), "tail": out[-1500:]}


def vitest_results(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    return {f"{Path(f['name']).name} > {t['title']}": t["status"] for f in data["testResults"] for t in f["assertionResults"]}


def grade_t2():
    rc_c, out_c = sh("vp check", cwd=run / "frontend")  # before probes are copied in
    comp = run / "frontend/src/components"
    shutil.copy(PROBES / "SharedAgentBarCancel.probe.test.ts", comp / "SharedAgentBarCancel.probe.test.ts")
    shutil.copy(PROBES / "tokens.test.ts", run / "frontend/src/styles/tokens.test.ts")
    out_json = run / ".local" / "vitest.json"
    out_json.parent.mkdir(exist_ok=True)
    rc_t, out_t = sh(f'vp test run --reporter=json --outputFile="{out_json}"', cwd=run / "frontend")
    res = vitest_results(out_json) if out_json.exists() else {}
    probe = {k: v for k, v in res.items() if k.startswith("SharedAgentBarCancel.probe")}
    tokens = {k: v for k, v in res.items() if k.startswith("tokens.test")}
    existing = {k: v for k, v in res.items() if k not in probe and k not in tokens}
    rc_b, out_b = sh("vp run build", cwd=run / "frontend")
    rc_v, out_v = sh("uv run --locked python scripts/verify_student_browser.py", timeout=600) if rc_b == 0 else (1, "build failed")
    return {"probe": probe, "tokens": tokens,
            "existing_failures": sorted(k for k, v in existing.items() if v != "passed"),
            "existing_total": len(existing), "test_rc": rc_t, "check_rc": rc_c, "build_rc": rc_b,
            "browser_pass_lines": len(re.findall(r"^PASS ", out_v, re.M)),
            "tail": (out_t[-600:] + "\n" + out_c[-400:] + "\n" + out_b[-400:] + "\n" + out_v[-400:])}


size = bundle()
result = {"run": run.name, "task": task, "bundle": bundle_id, "diff_bytes": size,
          **(grade_t1() if task == "T1" else grade_t2())}
(HERE / "secret" / "results").mkdir(exist_ok=True)
(HERE / "secret" / "results" / f"{run.name}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1),
                                                             encoding="utf-8")
print(json.dumps({k: v for k, v in result.items() if k != "tail"}, ensure_ascii=False))
