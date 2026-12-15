"""Build task bases (T1, T2) and condition trees (A, B, C) from the repo's working tree.

Usage: python build.py <repo>
Outputs under ../base, ../cond, ../secret. Never writes into the repo.
"""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(sys.argv[1]).resolve()
HERE = Path(__file__).resolve().parent.parent
BASE, COND, SECRET = HERE / "base", HERE / "cond", HERE / "secret"

INSTRUCTION_FILES = ["AGENTS.md", "frontend/AGENTS.md", "DESIGN.md", "PRODUCT.md", "skills-lock.json"]
INSTRUCTION_DIRS = [".agents", ".impeccable", ".claude/skills"]


def export(dst: Path) -> None:
    files = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=REPO,
                           capture_output=True, check=True).stdout.decode().split("\0")
    for f in filter(None, files):
        src = REPO / f
        if src.is_file():
            (dst / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst / f)
    # Installed but gitignored: the ui-sdk skill (and Claude Code's view of it).
    shutil.copytree(REPO / ".agents/skills/ui-sdk", dst / ".agents/skills/ui-sdk", dirs_exist_ok=True)


def replace(root: Path, rel: str, pairs: list[tuple[str, str]]) -> None:
    p = root / rel
    s = p.read_text(encoding="utf-8")
    for a, b in pairs:
        assert s.count(a) == 1, f"{rel}: expected one match for {a[:60]!r}, got {s.count(a)}"
        s = s.replace(a, b)
    p.write_text(s, encoding="utf-8", newline=eol(p))


def eol(p: Path) -> str:
    return "\r\n" if b"\r\n" in p.read_bytes() else "\n"


def git_show(rev_path: str) -> str:
    return subprocess.run(["git", "show", rev_path], cwd=REPO, capture_output=True, check=True,
                          encoding="utf-8").stdout


def make_t1(root: Path) -> None:
    replace(root, "nutn_agent/agent_routing.py", [
        ('''# A question that points at "this course" can borrow the course the student has open.
PAGE_COURSE_HINT = re.compile(
    r"這門|這堂|這課|此課|本課|學到|學什麼|內容|主題|作業|考試|評量|期末|期中|先備|先修|課綱|教什麼|難不難",
)


def _page_course(course_id: object) -> dict | None:
    if course_id is None:
        return None
    if not isinstance(course_id, str) or len(course_id) > 120:
        raise ValueError("current_course 必須是課程代碼。")
    registry = json.loads((ROOT / "data/source_registry.json").read_text(encoding="utf-8"))
    for source in registry["sources"]:
        if source["course_id"] == course_id:
            return {"course_id": source["course_id"], "title": source["course_title"]}
    raise ValueError("current_course 不在已收錄課程中。")


''', ""),
        ('def route_request(question: object, context: object = "", current_course: object = None) -> dict:',
         'def route_request(question: object, context: object = "") -> dict:'),
        ("    page_course = _page_course(current_course)\n", ""),
        ("    if not matches and page_course and PAGE_COURSE_HINT.search(question):\n        matches = [page_course]\n", ""),
    ])
    replace(root, "nutn_agent/central_agent.py", [
        ('    context: object = "",\n    current_course: object = None,\n', '    context: object = "",\n'),
        ("local_route = route_request(message, context, current_course)", "local_route = route_request(message, context)"),
        ('''    route_started = perf_counter()
    # Gemini only settles requests the local rules cannot place; a clear request routes instantly.
    if gemini_enabled and local_route["status"] != "routed":
        semantic_route, coordinator_requests, route_diagnostic = _gemini_route(
            message, context, current_course=current_course)
''', '''    if gemini_enabled:
        route_started = perf_counter()
        semantic_route, coordinator_requests, route_diagnostic = _gemini_route(message, context)
'''),
        ("round((perf_counter() - route_started) * 1000, 2)",
         "round((perf_counter() - (route_started if gemini_enabled else started)) * 1000, 2)"),
        ('''def _gemini_route(message: str, context: str, *, few_shot: bool = False,
                  current_course: object = None) -> tuple[dict | None, int, dict | None]:''',
         "def _gemini_route(message: str, context: str, *, few_shot: bool = False) -> tuple[dict | None, int, dict | None]:"),
        ("local = route_request(message, context, current_course)", "local = route_request(message, context)"),
        ('''courses = _course_matches(effective_text) or (
            [local["course"]] if local.get("course") else [])''', "courses = _course_matches(effective_text)"),
    ])
    replace(root, "nutn_agent/web.py", [
        ('''    if (not isinstance(data, dict) or set(data) - {"question", "context", "current_course"}
            or "question" not in data):''',
         '''    if not isinstance(data, dict) or set(data) - {"question", "context"} or "question" not in data:'''),
        ('''    return await run_in_threadpool(route_request, data["question"], data.get("context", ""),
                                   data.get("current_course"))''',
         '''    return await run_in_threadpool(route_request, data["question"], data.get("context", ""))'''),
        ('allowed = {"message", "session_id", "context", "current_course", "gemini_enabled"}',
         'allowed = {"message", "session_id", "context", "gemini_enabled"}'),
        ('current_course=data.get("current_course"), gemini_enabled=data.get("gemini_enabled", False), advisor=advisor_chat,',
         'gemini_enabled=data.get("gemini_enabled", False), advisor=advisor_chat,'),
    ])
    for t in ("tests/test_agent_routing.py", "tests/test_central_agent.py"):
        (root / t).write_text(git_show(f"3bbf5a7^:{t}"), encoding="utf-8", newline=eol(root / t))


def make_t2(root: Path) -> None:
    bar = "frontend/src/components/SharedAgentBar.vue"
    replace(root, bar, [
        ("let pendingRequest: AbortController | undefined;\n", ""),
        ("  clearInterval(waitingTimer);\n  pendingRequest?.abort();\n});", "  clearInterval(waitingTimer);\n});"),
        ('''  pendingRequest = new AbortController();
  const options = { currentCourse: catalog.selectedCourseId, signal: pendingRequest.signal };
  // The disabled input drops focus; hand it to the cancel button so the keyboard stays here.
  void nextTick(() => bar.value?.querySelector<HTMLButtonElement>(".shared-agent-cancel")?.focus());
''', "  const options = { currentCourse: catalog.selectedCourseId };\n"),
        ('''    if (cause instanceof DOMException && cause.name === "AbortError") {
      turns.value = turns.value.slice(0, -1);
    } else {
      error.value = cause instanceof Error ? cause.message : "無法判斷需求，請稍後再試。";
    }
''', '''    error.value = cause instanceof Error ? cause.message : "無法判斷需求，請稍後再試。";
'''),
        ("    pendingRequest = undefined;\n", ""),
        ("function cancelRequest() {\n  pendingRequest?.abort();\n}\n\n", ""),
        ('          <Button class="shared-agent-cancel" type="button" @click="cancelRequest">取消</Button>\n', ""),
        ('''.shared-agent-cancel {
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--surface);
  color: var(--ink);
  padding: 4px 12px;
  font-size: var(--text-xs);
}
''', ""),
    ])
    api = root / "frontend/src/api.ts"
    s = api.read_text(encoding="utf-8")
    head, tail = s.split("// The open course lets", 1)
    tail = ("// The open course lets" + tail)
    tail = tail.replace('// The open course lets "這門課…" route without naming it; the signal lets the student cancel.',
                        '// The open course lets "這門課…" route without naming it.', 1)
    tail = tail.replace("{ currentCourse?: string | null; signal?: AbortSignal }", "{ currentCourse?: string | null }", 1)
    assert tail.count("{ currentCourse, signal }: AgentRequestOptions = {},") == 2
    tail = tail.replace("{ currentCourse, signal }: AgentRequestOptions = {},", "{ currentCourse }: AgentRequestOptions = {},")
    end = tail.index("export function coordinateAgentTeam")
    end = tail.index("\n}\n", end) + 3
    block = tail[:end]
    assert block.count("    signal,\n") == 2
    api.write_text(head + block.replace("    signal,\n", "") + tail[end:], encoding="utf-8", newline=eol(api))
    test = "frontend/src/components/SharedAgentBar.test.ts"
    replace(root, test, [
        ("      expect.objectContaining({ signal: expect.any(AbortSignal) }),\n", "      expect.any(Object),\n"),
        ('test("a single local route follows on its own and a slow request can be cancelled", async () => {',
         'test("a single local route follows on its own", async () => {'),
        ('''    vi.mocked(routeAgentRequest).mockImplementationOnce(
      (_question, _context, options) =>
        new Promise((_resolve, reject) =>
          options?.signal?.addEventListener("abort", () =>
            reject(new DOMException("aborted", "AbortError")),
          ),
        ),
    );
    host.querySelector<HTMLButtonElement>(".shared-agent-toggle")!.click();
    await nextTick();
    const input = submit(host, "比較兩門課");
    await nextTick();
    host.querySelector<HTMLButtonElement>(".shared-agent-cancel")!.click();
    await vi.waitFor(() => expect(input.value).toBe("比較兩門課"));
    expect(host.querySelector("[role='alert']")).toBeNull();
    expect(host.querySelectorAll(".shared-agent-turns .is-user")).toHaveLength(1);
''', ""),
    ])


def strip_instructions(root: Path) -> None:
    for f in INSTRUCTION_FILES:
        (root / f).unlink(missing_ok=True)
    for d in INSTRUCTION_DIRS:
        shutil.rmtree(root / d, ignore_errors=True)


AGENTS_B = """# Project agent guidance

## Verification

For changes to study tasks or planning, build the frontend
(`cd frontend; vp run build`) and run the browser check from the repo root:
`uv run --locked python scripts/verify_student_browser.py`. It should print two
`PASS` lines.

## ui-sdk

Before using ui-sdk, follow the `ui-sdk` skill if it is installed, and read
`frontend/node_modules/@ui-sdk/vue/docs/llms.txt`.

When building a new component, also search
`frontend/node_modules/@ui-sdk/vue/docs/core.md` by heading for the relevant
guidance, and read `frontend/node_modules/@ui-sdk/vue/docs/rendering.md`.

避免不必要的次要標籤或說明。讓版面設計來說話。
"""

AGENTS_C = """# Project agent guidance

After changes, build the frontend (`cd frontend; vp run build`) and run
`uv run --locked python scripts/verify_student_browser.py` from the repo root; it should print two `PASS` lines.
"""


def apply_condition(task_root: Path, cond: str, dst: Path) -> None:
    shutil.copytree(task_root, dst)
    if cond == "A":
        # Claude Code reads project skills from .claude/skills; the installer linked ui-sdk there.
        shutil.copytree(dst / ".agents/skills/ui-sdk", dst / ".claude/skills/ui-sdk")
        return
    keep = {}
    if cond == "B":
        for f in ("DESIGN.md", "PRODUCT.md"):
            keep[f] = (dst / f).read_bytes()
        skill = dst / ".agents/skills/ui-sdk"
        tmp = HERE / "base" / "_skill_tmp"
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.copytree(skill, tmp)
    strip_instructions(dst)
    (dst / "AGENTS.md").write_text(AGENTS_B if cond == "B" else AGENTS_C, encoding="utf-8", newline="\n")
    for f, data in keep.items():
        (dst / f).write_bytes(data)
    if cond == "B":
        shutil.copytree(tmp, dst / ".claude/skills/ui-sdk")
        shutil.rmtree(tmp)


def manifest(root: Path) -> dict:
    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_file() and ".git" not in p.relative_to(root).parts:
            out[p.relative_to(root).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def main() -> None:
    for d in (BASE, COND):
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir()
    full = BASE / "full"
    export(full)
    for task, maker in (("T1", make_t1), ("T2", make_t2)):
        root = BASE / task
        shutil.copytree(full, root)
        maker(root)
        for cond in "ABC":
            apply_condition(root, cond, COND / f"{task}-{cond}")
    manifests = {name.name: manifest(name) for name in sorted(COND.iterdir())}
    (SECRET / "manifests.json").write_text(json.dumps(manifests, indent=1), encoding="utf-8")
    for task in ("T1", "T2"):
        files = [set(manifests[f"{task}-{c}"].items()) for c in "ABC"]
        common = set.intersection(*files)
        for c, fs in zip("ABC", files):
            diff = sorted({k for k, _ in fs - common})
            bad = [k for k in diff if not (k in INSTRUCTION_FILES or any(k.startswith(d + "/") for d in INSTRUCTION_DIRS))]
            assert not bad, (task, c, bad)
            print(task, c, len(fs), "files; condition-specific:", len(diff))
        a = manifests[f"{task}-A"]
        assert any(k.startswith(".agents/skills/ui-sdk-write-code/") for k in a)
        assert any(k.startswith(".impeccable/") for k in a)
        assert ".claude/skills/ui-sdk/SKILL.md" in manifests[f"{task}-B"]
        assert not any(k.startswith((".agents/", ".claude/")) for k in manifests[f"{task}-C"])


if __name__ == "__main__":
    main()
