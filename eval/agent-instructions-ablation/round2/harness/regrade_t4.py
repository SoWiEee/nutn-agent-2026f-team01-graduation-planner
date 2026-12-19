"""Amendment 1: rerun only the fixed T4 probe in each T4 run; replace results[probe]."""
import json, shutil, subprocess
from pathlib import Path
HERE = Path(__file__).resolve().parent.parent
probe = HERE / "secret/probes/T4/planExport.probe.test.ts"
for line in (HERE / "secret/key.jsonl").read_text(encoding="utf-8").splitlines():
    meta = json.loads(line)
    if meta.get("pilot") or meta["task"] != "T4":
        continue
    run = HERE / "runs" / meta["run"]
    shutil.copy(probe, run / "frontend/src/components" / probe.name)
    out = run / ".local" / "probe-v2.json"
    subprocess.run(f'vp test run src/components/{probe.name} --reporter=json --outputFile="{out}"', cwd=run / "frontend",
                   shell=True, capture_output=True)
    data = json.loads(out.read_text(encoding="utf-8"))
    new = {f"{Path(f['name']).name} > {t['title']}": t["status"] for f in data["testResults"] for t in f["assertionResults"]}
    rp = HERE / "secret/results" / f"{meta['run']}.json"
    res = json.loads(rp.read_text(encoding="utf-8"))
    res["probe_v1"], res["probe"] = res["probe"], new
    rp.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(meta["run"], sum(v == "passed" for v in new.values()), "/", len(new))
