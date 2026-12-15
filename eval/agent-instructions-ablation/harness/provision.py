"""Provision one replicate: python provision.py <cond-name> -> prints the run dir.

Copies the condition tree to runs/<random>, installs locked deps the same way for every
condition, then makes a single root commit (no remote, no history).
"""
import json
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
cond = sys.argv[1]
run = HERE / "runs" / secrets.token_hex(6)
shutil.copytree(HERE / cond if "/" in cond else HERE / "cond" / cond, run)
log = []
for cmd, cwd in ((["vp", "install", "--frozen-lockfile"], run / "frontend"),
                 (["uv", "sync", "--locked", "--all-groups"], run)):
    r = subprocess.run(" ".join(cmd), cwd=cwd, capture_output=True, encoding="utf-8", errors="replace", shell=True)
    log.append({"cmd": cmd, "rc": r.returncode, "tail": ((r.stdout or "") + (r.stderr or ""))[-400:]})
    if r.returncode:
        print(json.dumps(log), file=sys.stderr)
        sys.exit("provisioning failed")
git = ["git", "-c", "user.name=dev", "-c", "user.email=dev@example.invalid", "-c", "core.autocrlf=false"]
subprocess.run(["git", "init", "-q", "-b", "main"], cwd=run, check=True)
subprocess.run(git + ["add", "-A"], cwd=run, check=True)
subprocess.run(git + ["commit", "-q", "-m", "init"], cwd=run, check=True)
count = subprocess.run(["git", "log", "--all", "--oneline"], cwd=run, capture_output=True, text=True).stdout
assert len(count.strip().splitlines()) == 1, count
assert subprocess.run(["git", "cat-file", "-t", "3bbf5a7"], cwd=run, capture_output=True).returncode != 0
assert not subprocess.run(["git", "remote"], cwd=run, capture_output=True, text=True).stdout.strip()
(HERE / "secret" / "runs").mkdir(exist_ok=True)
(HERE / "secret" / "runs" / f"{run.name}.json").write_text(json.dumps({"cond": cond, "provision": log}), encoding="utf-8")
print(run)
