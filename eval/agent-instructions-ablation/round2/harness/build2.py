"""Build task bases (T3, T4) and conditions (A, B, C) from the repo working tree.
Usage: python build2.py <repo>. Writes only under the workspace."""
import hashlib, json, re, shutil, subprocess, sys
from pathlib import Path

REPO = Path(sys.argv[1]).resolve()
HERE = Path(__file__).resolve().parent.parent
BASE, COND, SECRET = HERE / "base", HERE / "cond", HERE / "secret"
INSTRUCTION_FILES = ["AGENTS.md", "DESIGN.md", "PRODUCT.md", "skills-lock.json"]
INSTRUCTION_DIRS = [".agents", ".impeccable", ".claude/skills"]
SKIP = ("eval/agent-instructions-ablation/", ".claude/")  # earlier ablation notes and local tool config never ship to runs


def eol(p): return "\r\n" if b"\r\n" in p.read_bytes() else "\n"


def git_show(spec): return subprocess.run(["git", "show", spec], cwd=REPO, capture_output=True, check=True,
                                          encoding="utf-8").stdout


def export(dst):
    files = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=REPO,
                           capture_output=True, check=True).stdout.decode().split("\0")
    for f in filter(None, files):
        if f.startswith(SKIP) or not (REPO / f).is_file():
            continue
        (dst / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO / f, dst / f)


def replace(root, rel, pairs):
    p = root / rel
    s = p.read_text(encoding="utf-8")
    for a, b in pairs:
        n = s.count(a)
        assert n == 1, f"{rel}: {n} matches for {a[:70]!r}"
        s = s.replace(a, b)
    p.write_text(s, encoding="utf-8", newline=eol(p))


def make_t3(root):
    c = root / "frontend/src/components"
    for f in ("SettingsMenu.vue", "SettingsMenu.test.ts"):
        (c / f).unlink()
    for f in ("DevModeSwitch.vue", "DevModeSwitch.test.ts"):
        (c / f).write_text(git_show(f"34240c6^:frontend/src/components/{f}"), encoding="utf-8", newline="\n")
    replace(root, "frontend/src/App.vue", [
        ('import SettingsMenu from "./components/SettingsMenu.vue";', 'import DevModeSwitch from "./components/DevModeSwitch.vue";'),
        ('<SettingsMenu :developer-mode="developerMode" @toggle-developer-mode="displayMode.toggle" />',
         '<DevModeSwitch :enabled="developerMode" @toggle="displayMode.toggle" />'),
    ])


def make_t4(root):
    c = root / "frontend/src/components"
    (c / "planExport.test.ts").unlink()
    (root / "frontend/public/plan-print.css").unlink()
    src = (c / "planExport.ts").read_text(encoding="utf-8")
    keep = src[: src.index("const DISCLAIMER")].rstrip() + "\n\n" + src[src.index("export function planFileName"):]
    keep = keep.replace("import type { PlannedCourseCandidate, SavedSemesterPlan }", "import type { SavedSemesterPlan }")
    (c / "planExport.ts").write_text(keep, encoding="utf-8", newline=eol(c / "planExport.ts"))
    sp = "frontend/src/components/SemesterPlanner.vue"
    text = (root / sp).read_text(encoding="utf-8")
    start = text.index("// Every export reads the saved version")
    end = text.index("function handlePlanAction")
    replace(root, sp, [
        ('import { categoryLabel, planFileName, planMarkdown, planPrintHtml } from "./planExport";',
         'import { categoryLabel, planFileName } from "./planExport";'),
        (text[start:end], ""),
        ('  if (action === "print") printPlan();\n', ""),
        ('              <MenuItem value="print">列印或存成 PDF</MenuItem>\n', ""),
        ('''        <Button data-variant="primary" type="button" @click="downloadPlan">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.download" /></svg>
          下載計畫
        </Button>
        <Button data-variant="secondary" type="button" @click="printPlan">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.printer" /></svg>
          列印或存成 PDF
        </Button>
''', ""),
    ])
    text = (root / sp).read_text(encoding="utf-8")
    m = re.search(r'          <Button\n            v-if="saved"\n[^<]*?@click="downloadPlan"\n          >\n.*?</Button>\n', text, re.S)
    assert m, "editor download button"
    (root / sp).write_text(text.replace(m.group(0), ""), encoding="utf-8", newline=eol(root / sp))
    left = (root / sp).read_text(encoding="utf-8")
    assert "downloadPlan" not in left and "printPlan" not in left and "列印或存成 PDF" not in left
    replace(root, "frontend/src/components/SemesterPlannerLibrary.test.ts", [
        ('''toEqual([\n    "列印或存成 PDF",\n    "下載 JSON 備份",\n    "刪除計畫",\n  ]);''', 'toEqual(["下載 JSON 備份", "刪除計畫"]);'),
        ("  entries[2]!.click();", "  entries[1]!.click();"),
    ])
    assert "下載計畫" not in left, [l for l in left.splitlines() if "下載計畫" in l]


AGENTS_C = """# Project agent guidance

After changes, build the frontend (`cd frontend; vp run build`) and run
`uv run --locked python scripts/verify_student_browser.py` from the repo root; it should print two `PASS` lines.
"""


def apply_condition(task_root, cond, dst):
    shutil.copytree(task_root, dst)
    if cond == "A":
        shutil.copytree(dst / ".agents/skills/ui-sdk", dst / ".claude/skills/ui-sdk")
        return
    saved = {f: (dst / f).read_bytes() for f in ("AGENTS.md", "DESIGN.md")} if cond == "B" else {}
    for f in INSTRUCTION_FILES:
        (dst / f).unlink(missing_ok=True)
    for d in INSTRUCTION_DIRS:
        shutil.rmtree(dst / d, ignore_errors=True)
    if cond == "B":
        for f, data in saved.items():
            (dst / f).write_bytes(data)
    else:
        (dst / "AGENTS.md").write_text(AGENTS_C, encoding="utf-8", newline="\n")


def manifest(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


def main():
    for d in (BASE, COND):
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir()
    full = BASE / "full"
    export(full)
    for task, maker in (("T3", make_t3), ("T4", make_t4)):
        root = BASE / task
        shutil.copytree(full, root)
        maker(root)
        for cond in "ABC":
            apply_condition(root, cond, COND / f"{task}-{cond}")
    manifests = {p.name: manifest(p) for p in sorted(COND.iterdir())}
    (SECRET / "manifests.json").write_text(json.dumps(manifests, indent=1), encoding="utf-8")
    for task in ("T3", "T4"):
        sets = [set(manifests[f"{task}-{c}"].items()) for c in "ABC"]
        common = set.intersection(*sets)
        for c, s in zip("ABC", sets):
            diff = sorted({k for k, _ in s - common})
            bad = [k for k in diff if not (k in INSTRUCTION_FILES or k.startswith(tuple(d + "/" for d in INSTRUCTION_DIRS)))]
            assert not bad, (task, c, bad)
            print(task, c, len(s), "files; condition-specific:", len(diff))
        assert ".claude/skills/ui-sdk/SKILL.md" in manifests[f"{task}-A"]
        assert "DESIGN.md" in manifests[f"{task}-B"] and "PRODUCT.md" not in manifests[f"{task}-B"]
        assert "DESIGN.md" not in manifests[f"{task}-C"]


main()
