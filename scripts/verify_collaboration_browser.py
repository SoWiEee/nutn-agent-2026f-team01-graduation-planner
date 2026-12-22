"""Verify collaboration with synthetic local data; --live explicitly calls Gemini."""

from __future__ import annotations

import argparse
import json
import os
import re
import socket
import sys
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.verify_student_browser import serve, verify
from nutn_agent.student_records import store_istu_snapshot


def run(page, base: str, live: bool):
    headers = {"Origin": base, "Sec-Fetch-Site": "same-origin"}

    def read(path):
        response = page.request.get(base + path, headers=headers)
        assert response.ok, response.status
        return response.json()

    def send(text):
        page.locator("#shared-agent-question").fill(text)
        page.get_by_role("button", name="送出需求", exact=True).click()

    verify(page, base)
    plans = read("/api/semester-plans")["plans"]
    plan = read("/api/semester-plans/" + plans[0]["id"])
    terms = plan["snapshot"]["terms"]
    candidates = [course for term in terms for course in term["courses"]]
    course = next(item for item in candidates if item["title"] == "計算機圖學")
    source = next(term["term"] for term in terms if course in term["courses"])
    # Keep this synthetic fixture focused on one course, with room to move it.
    assignments = {item["course_key"]: None for item in candidates}
    assignments[course["course_key"]] = source
    prepared = page.request.put(base + "/api/semester-plans/" + plan["id"], headers=headers, data={
        "expected_revision": plan["revision"], "basis_version": plan["basis_version"],
        "title": plan["title"], "assignments": assignments,
    })
    assert prepared.ok, prepared.text()
    plan = prepared.json()
    terms = plan["snapshot"]["terms"]
    target = next(term["term"] for term in terms if term["term"] != source
                  and term["term"].split("-")[1] in course["eligible_semesters"]
                  and sum(item["credits"] for item in term["courses"]) + course["credits"] <= plan["snapshot"]["max_credits"])
    page.goto(base + "/plan?plan_id=" + plan["id"])
    expect(page.get_by_role("button", name="查看與調整計畫")).to_be_visible()
    page.locator("#shared-agent-gemini").click()
    proposal = page.get_by_role("region", name="計畫調整提案")
    question = f"把計算機圖學移到 {target}"
    send("計算機圖學暫不安排")
    expect(proposal.get_by_role("button", name="批准並保存調整")).to_be_visible(timeout=60000)
    expect(proposal.get_by_text(f"{source} → 暫不安排", exact=True)).to_be_visible()
    assert read("/api/semester-plans/" + plan["id"]) == plan
    expect(page.locator(".term-outgoing")).to_contain_text("暫不安排")
    send(f"改成 {target}")
    expect(proposal.get_by_role("button", name="批准並保存調整")).to_be_visible(timeout=60000)
    expect(proposal.get_by_text(f"{source} → {target}", exact=True)).to_be_visible()
    assert read("/api/semester-plans/" + plan["id"])["revision"] == plan["revision"]
    expect(page.locator(".planned-term").filter(has_text=target).locator(".term-incoming")).to_contain_text("計算機圖學")
    expect(page.locator(".term-outgoing")).to_contain_text(f"移至 {target}")
    proposal.get_by_role("button", name="拒絕調整").click()
    expect(page.locator(".term-incoming, .term-outgoing")).to_have_count(0)
    assert read("/api/semester-plans/" + plan["id"]) == plan
    send(question)
    expect(proposal.get_by_role("button", name="批准並保存調整")).to_be_visible(timeout=60000)
    proposal.get_by_role("button", name="批准並保存調整").click()
    expect(page.locator(".shared-agent-turns").get_by_text("已批准並保存調整。", exact=False)).to_be_visible()
    updated = read("/api/semester-plans/" + plan["id"])
    assert updated["revision"] == plan["revision"] + 1
    assert updated["assignments"][course["course_key"]] == target
    send("把那門課移到下學期")
    expect(page.locator(".shared-agent-turns").get_by_text("請一次指定一門課", exact=False)).to_be_visible(timeout=60000)
    assert read("/api/semester-plans/" + plan["id"]) == updated
    print("PASS plan: unschedule preview, follow-up adjustment, reject unchanged, approve persisted, ambiguity unchanged")

    # Manual moves use the same draft, and only an explicit save may persist them.
    origin = page.locator(f'.planned-term[data-term="{target}"]')
    destination = page.locator(f'.planned-term[data-term="{source}"]')
    draggable = origin.locator('li[draggable="true"] strong').filter(has_text="計算機圖學")
    blocked = next((term["term"] for term in terms
                    if term["term"].split("-")[1] not in course["eligible_semesters"]), None)
    if blocked:
        draggable.drag_to(page.locator(f'.planned-term[data-term="{blocked}"] h4'))
        expect(page.locator(".move-toolbar")).to_contain_text("缺少開課依據")
        expect(origin).to_contain_text("計算機圖學")
    draggable.drag_to(destination.locator("h4"))
    expect(destination).to_contain_text("計算機圖學")
    assert read("/api/semester-plans/" + plan["id"]) == updated
    page.get_by_role("button", name="保存修改", exact=True).click()
    expect(page.get_by_role("region", name="已保存計畫摘要")).to_be_visible()
    moved = read("/api/semester-plans/" + plan["id"])
    assert moved["revision"] == updated["revision"] + 1
    assert moved["assignments"][course["course_key"]] == source
    print("PASS drag: draft only until saved; version and destination checked")
    page.goto(base + "/advisor")
    # A fresh page asks once whether to use Gemini; the notebook steps run locally.
    page.get_by_role("button", name="只用本機導覽", exact=True).click()
    notebook = page.get_by_role("region", name="探索筆記與接續")
    before = read("/api/study-tasks")
    send("記下圖學探索筆記")
    notebook.get_by_role("button", name="拒絕", exact=True).click()
    assert read("/api/study-tasks") == before
    send("記下圖學探索筆記")
    notebook.get_by_role("button", name="批准保存", exact=True).click()
    expect(notebook.get_by_text("已保存到這台電腦", exact=False)).to_be_visible()
    send("加入行動試做一個旋轉立方體")
    notebook.get_by_role("button", name="批准保存", exact=True).click()
    expect(notebook.get_by_role("listitem").filter(has_text="試做一個旋轉立方體")).to_be_visible()
    board = page.get_by_role("region", name="持續學習任務")
    expect(board.get_by_role("region", name="目前任務")).to_contain_text("試做一個旋轉立方體")
    board.get_by_role("searchbox").fill("旋轉立方體")
    expect(board.locator(".journal-history li")).to_have_count(1)
    page.reload()
    page.get_by_role("button", name="只用本機導覽", exact=True).click()
    send("繼續圖學探索筆記")
    expect(notebook.get_by_role("listitem").filter(has_text="試做一個旋轉立方體")).to_be_visible()
    task = next(item for item in read("/api/study-tasks")["tasks"] if item["title"] == "圖學探索筆記")
    page.locator("#shared-agent-gemini").click()
    send("下一步先提醒我已保存的行動，再說明可以如何開始。")
    consent = notebook.get_by_role("group", name="接續討論確認")
    consent.get_by_role("button", name="取消", exact=True).click()
    assert read("/api/study-tasks/" + task["id"]) == task
    send("下一步先提醒我已保存的行動，再說明可以如何開始。")
    with page.expect_response(lambda response: response.url.endswith("/api/agent/task-discuss"), timeout=60000) as pending:
        consent.get_by_role("button", name="同意並接續討論").click()
    assert pending.value.ok, pending.value.status
    answer = pending.value.json()["answer"]
    assert "立方體" in answer, "Answer omitted the saved action"
    expect(notebook.locator(".notebook-answer")).to_contain_text("立方體")
    assert read("/api/study-tasks/" + task["id"]) == task
    board.get_by_role("searchbox").fill("光照")
    board.locator(".journal-history button").first.click()
    board.get_by_role("button", name="從回顧開始下一次探索").click()
    expect(board.get_by_label("目前想釐清或完成什麼")).to_have_value("我想繼續嘗試光照")
    expect(board.get_by_label("任務名稱")).to_be_focused()
    assert len(read("/api/study-tasks")["tasks"]) == len(before["tasks"]) + 1
    print("PASS exploration: reject unchanged, note/action persisted, reload, opt-in grounded continuation")
    print("LIVE_PASS" if live else "LIVE_NOT_RUN simulated Gemini responses")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--channel", default="msedge")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="nutn-collaboration-") as directory, ExitStack() as stack:
        stack.enter_context(patch.dict(os.environ, {"NUTN_PRIVATE_DIR": directory}))
        if not args.live:
            def fake_generate(contents, instruction, schema=None):
                if schema and "verdict" in schema["properties"]:
                    return json.dumps({"verdict": "safe"})
                if schema:
                    if "暫不安排" in contents:
                        return json.dumps({"action": "unschedule", "course": "計算機圖學", "target": ""})
                    matched_term = re.search(r"\d{3}-[12]", contents)
                    target = matched_term.group() if matched_term else ""
                    return json.dumps({"action": "clarify" if "那門" in contents else "move", "course": "" if "那門" in contents else "計算機圖學", "target": "" if "那門" in contents else target})
                return "已保存的行動是試做一個旋轉立方體，可以先建立場景。"
            stack.enter_context(patch("nutn_agent.agent_collaboration._generate", side_effect=fake_generate))
        store_istu_snapshot([{"term": "115-1", "title": "資料結構", "credits": 3}])
        with sync_playwright() as playwright, socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            base = f"http://127.0.0.1:{listener.getsockname()[1]}"
            with serve(listener):
                browser = playwright.chromium.launch(channel=args.channel)
                try:
                    page = browser.new_page(viewport={"width": 1440, "height": 960})
                    errors = []
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    run(page, base, args.live)
                    assert not errors, errors
                finally:
                    browser.close()


if __name__ == "__main__":
    main()
