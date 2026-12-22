"""Exercise the Dev inspector in an isolated browser. --live uses Gemini ADC."""
import argparse
import json
import os
import socket
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.verify_student_browser import serve


def verify(page, base, live, shots):
    def click(label):
        page.get_by_text(label, exact=True).first.click()

    def navigate(title):
        page.get_by_role("navigation", name="規劃工作區").get_by_role("link", name=title).click()

    def inspect(name, *expected):
        page.locator(".trace-trigger").click()
        panel = page.locator(".run-dialog")
        article = panel.locator("article")
        for text in expected:
            expect(article).to_contain_text(text)
        with page.expect_download() as download:
            click("下載去識別化 JSON")
        raw = download.value.path().read_text(encoding="utf-8")
        assert "test@example.com" not in raw and "3D遊戲開發" not in raw
        records = json.loads(raw)
        assert records[0]["id"] in article.inner_text()
        if shots:
            shots.mkdir(exist_ok=True, parents=True)
            page.screenshot(path=shots / f"{name}.png", animations="disabled")
        click("關閉")
        print("PASS", name, expected, flush=True)
        return records[0]["id"]

    page.goto(base + "/overview")
    expect(page.locator(".trace-trigger")).to_have_count(0)
    page.get_by_role("button", name="設定", exact=True).click()
    page.get_by_text("Dev 開發模式").first.click()
    page.keyboard.press("Escape")
    navigate("修課計畫")
    click("查詢規則與規劃問題")
    click("查詢112入學的畢業規則")
    click("LangGraph")
    click("開始查詢")
    click("執行紀錄（Dev）")
    first = inspect("workflow", "Orchestration", "langgraph", "verify")
    navigate("探索課程")
    page.get_by_placeholder("輸入課程名稱").fill("計算機圖學")
    page.locator(".course-choice").first.click()
    page.locator("#question").fill("test@example.com 期末專題一定要用 Unity 做 3D 遊戲嗎？")
    if live:
        page.locator("#ask-form .gemini-switch").click()
    page.locator("#ask-form button[type=submit]").click()
    click("Dev · 本次問答執行與模型診斷")
    items = ["RAG", "Tool Calling", "read_course_data", "Safety", "insufficient_evidence"]
    if live:
        items.append("pii_redacted")
    run = inspect("question", *items)
    expect(page.locator(".answer-dev-details")).to_contain_text(run)
    # The page's own button opens that exact run.
    page.locator(".answer-dev-details").get_by_role("button", name="在執行紀錄查看").click()
    panel = page.locator(".run-dialog")
    expect(panel.locator(".run-id code")).to_have_text(run)
    # Layout size: the bounding box also moves with the opening scale.
    layout = "el => [el.offsetWidth, el.offsetHeight]"
    size = panel.evaluate(layout)
    panel.get_by_role("button", name="Safety", exact=True).click()
    if shots:
        page.screenshot(path=shots / "safety.png", animations="disabled")
    panel.get_by_role("button", name="規劃流程").click()
    expect(panel.locator("article")).to_contain_text(first)
    expect(panel.locator(".run-steps li").first).to_be_visible()
    assert panel.evaluate(layout) == size, "switching runs must not resize the dialog"
    click("關閉")
    if live:
        page.locator("#shared-agent-gemini").click()
        page.locator("#shared-agent-question").fill("我喜歡做遊戲和3D圖學，想了解可以往什麼方向學習，推薦適合的課程")
        page.get_by_role("button", name="送出需求").click()
        page.get_by_text("Dev · 中央分派紀錄", exact=True).click(timeout=90000)
        run = inspect("team", "Multi-Agent", "learning_advisor", "已完成")
        expect(page.locator(".shared-agent-trace")).to_contain_text(run)
        navigate("我的首頁")
        page.get_by_role("link", name="探索筆記", exact=True).click()
        click("開發測試 · 直接呼叫方向探索")
        page.locator("main textarea:visible").first.fill("我喜歡計算機圖學和3D遊戲開發，請記住我的興趣")
        switch = page.locator("main .gemini-switch").first
        if switch.get_attribute("aria-checked") != "true":
            switch.click()
        page.locator("main button[type=submit]:visible").first.click()
        page.get_by_text("批准並新增記憶", exact=True).click(timeout=90000)
        page.locator(".proposal-status").wait_for(state="hidden")
        page.locator(".trace-trigger").click()
        panel.get_by_role("button", name="記憶決定").first.click()
        expect(panel.locator("article")).to_contain_text("版本 1")
        expect(panel.locator("article")).to_contain_text("pending_approval")
        if shots:
            page.screenshot(path=shots / "memory.png", animations="disabled")
        print("PASS Memory", flush=True)
    else:
        page.locator(".trace-trigger").click()
    click("清除紀錄")
    expect(panel.locator("article")).to_have_count(0)
    click("關閉")
    page.locator(".settings-trigger").click()
    page.get_by_text("Dev 開發模式").first.click()
    expect(page.locator(".trace-trigger")).to_have_count(0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--channel")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--shots", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as tmp, patch.dict(os.environ, {
        "NUTN_PRIVATE_DIR": tmp, "NUTN_SAFETY_AUDIT_PATH": str(Path(tmp) / "audit.jsonl")
    }), sync_playwright() as pw, socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        with serve(listener):
            browser = pw.chromium.launch(channel=args.channel)
            page = browser.new_page(viewport={"width": 1440, "height": 960}, device_scale_factor=1.5)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            verify(page, f"http://127.0.0.1:{listener.getsockname()[1]}", args.live, args.shots)
            assert not errors, errors
            browser.close()
