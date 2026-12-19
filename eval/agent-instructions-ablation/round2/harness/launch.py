"""Run all 18 scored replicates, 3 at a time, in a pre-drawn balanced order."""
import random
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
rng = random.Random(20261219)
jobs = []
for rep in range(3):
    for task in ("T3", "T4"):
        conds = list("ABC")
        rng.shuffle(conds)
        jobs += [(task, c) for c in conds]
(HERE / "secret" / "order.txt").write_text("\n".join(f"{t} {c}" for t, c in jobs), encoding="utf-8")


def one(job):
    task, cond = job
    r = subprocess.run([sys.executable, str(HERE / "tools/run.py"), task, cond], capture_output=True,
                       encoding="utf-8", errors="replace")
    print(task, cond, r.returncode, (r.stdout or "")[-300:], (r.stderr or "")[-300:], flush=True)


with ThreadPoolExecutor(3) as pool:
    list(pool.map(one, jobs))
print("ALL DONE", flush=True)
