"""Exercise the built Vue app and real FastAPI routes using temporary student data."""

from __future__ import annotations

import argparse
import re
import socket
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
from unittest.mock import patch

import uvicorn
from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nutn_agent import web
from nutn_agent.plan_store import PlanStore
from nutn_agent.preferences import get_preferences
from nutn_agent.student_records import sources_payload, store_istu_snapshot, student_records_payload
from nutn_agent.study_tasks import StudyTaskStore


@contextmanager
def serve(listener: socket.socket, private: Path):
    server = uvicorn.Server(uvicorn.Config(web.app, log_level="warning"))
    thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    with (
        patch.object(web.preferences, "get_preferences", lambda: get_preferences(
            storage=private / "preferences.json"
        )),
        patch.object(web, "sources_payload", lambda: sources_payload(storage=private / "records.json")),
        patch.object(web, "StudyTaskStore", lambda: StudyTaskStore(private / "tasks.json")),
        patch.object(web, "PlanStore", lambda: PlanStore(private / "plans.json")),
        patch.object(web, "student_records_payload", lambda: student_records_payload(
            storage=private / "records.json", normalized_storage=private / "normalized.json"
        )),
    ):
        thread.start()
        try:
            deadline = monotonic() + 10
            while not server.started:
                if not thread.is_alive() or monotonic() >= deadline:
                    raise RuntimeError("FastAPI did not start within 10 seconds.")
                sleep(0.02)
            yield
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            if thread.is_alive():
                raise RuntimeError("FastAPI did not stop within 10 seconds.")


def create_task(page, title: str, kind: str):
    board = page.get_by_role("region", name="持續學習任務")
    board.get_by_label("任務方式").select_option(kind)
    board.get_by_label("任務名稱").fill(title)
    board.get_by_label("目前想釐清或完成什麼").fill("用合成資料確認下一步")
    if kind == "directed":
        board.get_by_label("先排我挑選的公開課程").check()
        board.get_by_text("挑選公開課程", exact=False).click()
        board.get_by_label("搜尋課程").fill("計算機圖學")
        board.get_by_role("checkbox", name="計算機圖學", exact=False).check()
    board.get_by_role("button", name="建立並等待確認").click()
    active = board.get_by_role("region", name="目前任務")
    expect(active.get_by_role("heading", name=title)).to_be_visible()
    expect(active.get_by_role("button", name="帶到修課計畫建立候選")).to_have_count(0)
    active.get_by_role("button", name="確認這個優先順序").click()
    expect(active.get_by_role("button", name="帶到修課計畫建立候選")).to_be_visible()
    return active


def verify(page, base_url: str):
    page.goto(f"{base_url}/overview")
    active = create_task(page, "圖學規劃", "directed")
    active.get_by_role("button", name="帶到修課計畫建立候選").click()
    expect(page).to_have_url(re.compile(r"/plan\?task_id="))
    expect(page.get_by_text("已接續「圖學規劃」", exact=False)).to_be_visible()
    with page.expect_response(lambda response: response.url == f"{base_url}/api/semester-plan") as pending:
        page.get_by_role("button", name="建立候選規劃", exact=True).click()
    response = pending.value
    assert response.ok, f"Plan preview returned HTTP {response.status}"
    request = response.request.post_data_json
    assert request["priority_policy"] == "selected_first", "Plan preview lost confirmed priority"
    assert request["selected_course_ids"] == ["computer-graphics"], "Plan preview lost selected course"
    expect(page.get_by_role("heading", name="本次帶入的課程")).to_be_visible()
    plans = page.request.get(
        f"{base_url}/api/semester-plans",
        headers={"Origin": base_url, "Sec-Fetch-Site": "same-origin"},
    )
    assert plans.ok, f"Plan list returned HTTP {plans.status}"
    assert plans.json()["plans"] == [], "Preview wrote a plan"
    page.locator("#semester-plan-title").fill("圖學候選計畫")
    page.get_by_role("button", name="保存計畫", exact=True).click()
    expect(page.get_by_text("已保存到這台電腦。", exact=False)).to_be_visible()
    page.goto(f"{base_url}/overview")
    page.get_by_role("link", name="圖學候選計畫").click()
    expect(page.locator("#semester-plan-title")).to_have_value("圖學候選計畫")
    print("PASS directed: confirmed priority, preview, explicit save, overview readback")

    page.goto(f"{base_url}/overview")
    active = create_task(page, "探索學習方向", "exploratory")
    active.get_by_label("保存下一步學習行動").fill("試做小型場景")
    active.get_by_role("button", name="保存行動").click()
    active.get_by_label("回顧結果").fill("我想繼續嘗試光照")
    active.get_by_role("button", name="保存回顧").click()
    expect(active.get_by_text("回顧：我想繼續嘗試光照")).to_be_visible()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channel", help="Optional Playwright browser channel, e.g. msedge")
    parser.add_argument("--failure-trace", type=Path, help="Write a Playwright trace on failure")
    args = parser.parse_args()
    if not (web.FRONTEND_DIST / "index.html").is_file():
        parser.error("Build the frontend first: cd frontend && vp build")
    with TemporaryDirectory(prefix="nutn-browser-") as temporary, sync_playwright() as playwright:
        private = Path(temporary)
        store_istu_snapshot([{"term": "115-1", "title": "資料結構", "credits": 3}],
                            storage=private / "records.json")
        browser = playwright.chromium.launch(channel=args.channel)
        try:
            context = browser.new_context(viewport={"width": 1440, "height": 960})
            if args.failure_trace:
                context.tracing.start(screenshots=True, snapshots=True)
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            for first_run in (True, False):
                with socket.socket() as listener:
                    listener.bind(("127.0.0.1", 0))
                    url = f"http://127.0.0.1:{listener.getsockname()[1]}"
                    with serve(listener, private):
                        if first_run:
                            verify(page, url)
                        else:
                            page.goto(f"{url}/overview")
                            page.get_by_role("button", name="探索學習方向", exact=False).click()
                            active = page.get_by_role("region", name="目前任務")
                            expect(active.get_by_text("試做小型場景")).to_be_visible()
                            expect(active.get_by_text("回顧：我想繼續嘗試光照")).to_be_visible()
            assert not errors, f"Uncaught browser errors: {errors}"
            print("PASS exploratory: action and review read back after restarting FastAPI")
        except Exception:
            if args.failure_trace:
                args.failure_trace.parent.mkdir(parents=True, exist_ok=True)
                context.tracing.stop(path=args.failure_trace)
                print(f"Failure trace: {args.failure_trace}", file=sys.stderr)
            raise
        finally:
            browser.close()


if __name__ == "__main__":
    main()
