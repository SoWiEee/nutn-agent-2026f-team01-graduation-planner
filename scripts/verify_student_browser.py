"""Exercise the built Vue app and real FastAPI routes using temporary student data."""

from __future__ import annotations

import argparse
import os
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
from nutn_agent.student_records import store_istu_snapshot


@contextmanager
def serve(listener: socket.socket):
    server = uvicorn.Server(uvicorn.Config(web.app, log_level="warning"))
    thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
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
    board.get_by_role("button", name="建立新任務").click()
    kind_label = {"directed": "已有方向", "exploratory": "仍在探索"}[kind]
    board.get_by_role("radiogroup", name="任務方式").get_by_role("radio", name=kind_label).click()
    board.get_by_label("任務名稱").fill(title)
    board.get_by_label("目前想釐清或完成什麼").fill("用合成資料確認下一步")
    if kind == "directed":
        board.get_by_text("選課與排課設定（選填）", exact=True).click()
        board.get_by_label("先排我挑選的公開課程").check()
        board.get_by_text("挑選公開課程", exact=False).click()
        board.get_by_label("搜尋課程").fill("計算機圖學")
        board.get_by_role("checkbox", name="計算機圖學", exact=False).check()
    board.get_by_role("button", name="建立任務", exact=True).click()
    active = board.get_by_role("region", name="目前任務")
    expect(active.get_by_role("heading", name=title)).to_be_visible()
    expect(active.get_by_role("button", name="帶到修課計畫建立候選")).to_have_count(0)
    if kind == "directed":
        active.get_by_role("button", name="確認這個優先順序").click()
        expect(active.get_by_role("button", name="帶到修課計畫建立候選")).to_be_visible()
    else:
        expect(active.get_by_role("button", name="確認這個優先順序")).to_have_count(0)
    return active


def verify(page, base_url: str):
    page.goto(f"{base_url}/overview")
    active = create_task(page, "圖學規劃", "directed")
    active.get_by_role("button", name="帶到修課計畫建立候選").click()
    expect(page).to_have_url(re.compile(r"/plan\?task_id="))
    expect(page.get_by_text("已接續「圖學規劃」", exact=False)).to_be_visible()
    with page.expect_response(lambda response: response.url == f"{base_url}/api/semester-plan") as pending:
        page.get_by_role("button", name="建立候選計畫", exact=True).click()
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
    page.get_by_role("button", name="查看與調整計畫").click()
    expect(page.locator("#semester-plan-title")).to_have_value("圖學候選計畫")
    print("PASS directed: confirmed priority, preview, explicit save, overview readback")

    page.goto(f"{base_url}/overview")
    active = create_task(page, "探索學習方向", "exploratory")
    active.get_by_label("保存下一步學習行動").fill("試做小型場景")
    active.get_by_role("button", name="保存行動").click()
    active.get_by_label("回顧結果").fill("我想繼續嘗試光照")
    active.get_by_role("button", name="保存回顧").click()
    expect(active.get_by_text("回顧：我想繼續嘗試光照")).to_be_visible()


def verify_navigation(page, base_url: str):
    page.goto(f"{base_url}/overview")
    nav = page.get_by_role("navigation", name="規劃工作區")
    expect(nav.get_by_role("link")).to_have_text(["我的首頁", "探索課程", "修課計畫", "畢業進度"])
    for name in ("探索課程", "修課計畫", "畢業進度", "我的首頁"):
        nav.get_by_role("link", name=name).click()
        expect(page.get_by_role("heading", level=1, name=name)).to_be_visible()
    page.get_by_role("link", name="探索筆記", exact=True).click()
    expect(page).to_have_url(re.compile(r"/advisor"))
    page.get_by_role("link", name="返回我的首頁").click()
    page.get_by_role("button", name="設定", exact=True).click()
    page.get_by_role("menuitem", name="資料來源").click()
    expect(page).to_have_url(re.compile(r"/sources"))
    page.keyboard.press("Control+Backslash")
    expect(page.get_by_role("button", name="開啟顧問")).to_be_visible()
    page.keyboard.press("Control+Backslash")
    expect(page.locator("#shared-agent-question")).to_be_focused()
    print("PASS navigation: four tabs, notes, sources and focus mode")


def verify_chat_plan(page, base_url: str):
    page.goto(f"{base_url}/overview")
    page.get_by_role("button", name="只用本機導覽", exact=True).click()
    page.get_by_role("button", name="比較兩門課", exact=True).click()
    expect(page).to_have_url(re.compile(r"/courses#course-comparison-heading"))
    page.get_by_role("button", name="新對話", exact=True).click()
    expect(page.locator(".shared-agent-turns")).to_have_count(0)
    page.get_by_role("link", name="選一門課提問").click()
    for title in ("計算機圖學", "資料探勘"):
        page.get_by_placeholder("輸入課程名稱").fill(title)
        page.get_by_label("加入比較" + title, exact=True).first.check()
    page.get_by_role("button", name="比較選取的課程").click()
    with page.expect_download() as comparison:
        page.get_by_role("button", name="下載課綱比較").click()
    assert "資料探勘" in comparison.value.path().read_text(encoding="utf-8")
    page.get_by_role("button", name="試排計算機圖學").click()
    page.get_by_role("button", name="用目前設定試排").click()
    page.get_by_role("button", name="去確認並命名").click()
    page.locator("#semester-plan-title").fill("對話圖學計畫")
    page.get_by_role("button", name="保存計畫", exact=True).click()
    with page.expect_download() as plan:
        page.get_by_role("button", name="下載已保存的計畫").click()
    content = plan.value.path().read_text(encoding="utf-8")
    assert "對話圖學計畫" in content and "計算機圖學" in content
    print("PASS chat: compare, preview, explicit save and download")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channel", help="Optional Playwright browser channel, e.g. msedge")
    parser.add_argument("--failure-trace", type=Path, help="Write a Playwright trace on failure")
    args = parser.parse_args()
    if not (web.FRONTEND_DIST / "index.html").is_file():
        parser.error("Build the frontend first: cd frontend && vp build")
    with (TemporaryDirectory(prefix="nutn-browser-") as temporary,
          # os.environ is process-wide, so the server thread sees the temp private dir too.
          patch.dict(os.environ, {"NUTN_PRIVATE_DIR": str(Path(temporary).resolve())}),
          sync_playwright() as playwright):
        store_istu_snapshot([{"term": "115-1", "title": "資料結構", "credits": 3}])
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
                    with serve(listener):
                        if first_run:
                            verify_navigation(page, url)
                            verify(page, url)
                            verify_chat_plan(page, url)
                        else:
                            page.goto(f"{url}/overview")
                            page.get_by_role("button", name="探索學習方向", exact=False).click()
                            active = page.get_by_role("region", name="目前任務")
                            expect(active.get_by_text("試做小型場景")).to_be_visible()
                            expect(active.get_by_text("回顧：我想繼續嘗試光照")).to_be_visible()
                            active.get_by_role("button", name="和顧問接著聊").click()
                            draft = page.locator("#shared-agent-question")
                            expect(draft).to_have_value(re.compile("試做小型場景.*我想繼續嘗試光照"))
                            expect(page.locator(".shared-agent-turns")).to_have_count(0)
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
