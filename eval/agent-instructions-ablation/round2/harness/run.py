"""Run one replicate end to end: python run.py <T1|T2> <A|B|C> [--pilot]

provision -> claude -p (isolated) -> transcript -> grade. Mapping to blinded bundle id goes to secret/key.json.
"""
import json
import secrets
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
task, cond = sys.argv[1], sys.argv[2]
pilot = "--pilot" in sys.argv
PROMPTS = json.loads((HERE / "tools" / "prompts.json").read_text(encoding="utf-8"))
MODEL = "claude-opus-5-5"


def main():
    run = Path(subprocess.run([sys.executable, str(HERE / "tools/provision.py"), f"{task}-{cond}"],
                              capture_output=True, text=True, check=True).stdout.strip().splitlines()[-1])
    prompt = PROMPTS["pilot"] if pilot else PROMPTS[task]
    cmd = ["claude", "-p", prompt, *PROMPTS["flags"], "--model", MODEL, "--output-format", "stream-json",
           "--verbose", "--no-session-persistence", "--max-turns", "150", "--permission-mode", "acceptEdits",
           "--settings", str(HERE / "tools" / "deny.json")]
    tdir = HERE / "secret" / "transcripts"
    tdir.mkdir(parents=True, exist_ok=True)
    transcript = tdir / f"{run.name}.jsonl"
    started = time.time()
    with transcript.open("w", encoding="utf-8") as out:
        try:
            r = subprocess.run(cmd, cwd=run, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, timeout=3600,
                               encoding="utf-8", errors="replace")
            rc = r.returncode
        except subprocess.TimeoutExpired:
            rc = "timeout"
    meta = {"run": run.name, "task": task, "cond": cond, "pilot": pilot, "rc": rc,
            "seconds": round(time.time() - started), "cmd": cmd[3:]}
    if not pilot:
        bundle_id = secrets.token_hex(4)
        meta["bundle"] = bundle_id
        g = subprocess.run([sys.executable, str(HERE / "tools/grade.py"), str(run), task, bundle_id],
                           capture_output=True, encoding="utf-8", errors="replace")
        meta["grade_rc"] = g.returncode
    key = HERE / "secret" / "key.jsonl"
    with key.open("a", encoding="utf-8") as f:
        f.write(json.dumps(meta, ensure_ascii=False) + "\n")
    print(json.dumps(meta, ensure_ascii=False))


main()
