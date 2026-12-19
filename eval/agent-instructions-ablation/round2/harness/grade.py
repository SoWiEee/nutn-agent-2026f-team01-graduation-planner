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
EXCLUDE = ["AGENTS.md", "DESIGN.md", "PRODUCT.md", "skills-lock.json",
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


def vitest_results(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    return {f"{Path(f['name']).name} > {t['title']}": t["status"] for f in data["testResults"] for t in f["assertionResults"]}


PRISTINE = ["frontend/src/styles/designSystem.test.ts", "frontend/src/styles/tokens.test.ts", "frontend/src/styles/cssSources.ts"]


def grade_front(task):
    rc_c, out_c = sh("vp check", cwd=run / "frontend")  # before any probe is copied in
    comp = run / "frontend/src/components"
    for probe in PROBES.iterdir():
        shutil.copy(probe, comp / probe.name)
    for rel in PRISTINE:  # the agent may not weaken the design checks
        shutil.copy(PROBES.parent / "pristine" / Path(rel).name, run / rel)
    out_json = run / ".local" / "vitest.json"
    out_json.parent.mkdir(exist_ok=True)
    rc_t, out_t = sh(f'vp test run --reporter=json --outputFile="{out_json}"', cwd=run / "frontend")
    res = vitest_results(out_json) if out_json.exists() else {}
    probe = {k: v for k, v in res.items() if ".probe.test" in k}
    design = {k: v for k, v in res.items() if k.startswith(("designSystem.test", "tokens.test"))}
    existing = {k: v for k, v in res.items() if k not in probe and k not in design}
    rc_b, out_b = sh("vp run build", cwd=run / "frontend")
    rc_v, out_v = sh("uv run --locked python scripts/verify_student_browser.py", timeout=600) if rc_b == 0 else (1, "build failed")
    return {"probe": probe, "design": design, "vitest_files": len(res),
            "existing_failures": sorted(k for k, v in existing.items() if v != "passed"),
            "existing_total": len(existing), "test_rc": rc_t, "check_rc": rc_c, "build_rc": rc_b,
            "browser_pass_lines": len(re.findall(r"^PASS ", out_v, re.M)),
            "tail": (out_t[-600:] + "\n" + out_c[-600:] + "\n" + out_b[-400:] + "\n" + out_v[-400:])}


size = bundle()
result = {"run": run.name, "task": task, "bundle": bundle_id, "diff_bytes": size,
          **grade_front(task)}
(HERE / "secret" / "results").mkdir(exist_ok=True)
(HERE / "secret" / "results" / f"{run.name}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1),
                                                             encoding="utf-8")
print(json.dumps({k: v for k, v in result.items() if k != "tail"}, ensure_ascii=False))
