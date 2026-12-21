"""Live Edge regression for the student advisor. Uses the local app; never saves a plan."""
import argparse

from playwright.sync_api import expect, sync_playwright


def verify(page, base: str, course: str, question: str, *, passed: bool):
    page.goto(base + "/overview")
    page.get_by_role("button", name="啟用 Gemini 顧問").click()

    def ask(message):
        page.locator("#shared-agent-question").fill(message)
        with page.expect_response(lambda response: response.url.endswith("/api/agent/team"), timeout=90000) as pending:
            page.get_by_role("button", name="送出需求").click()
        response = pending.value.json()
        coordinator = response["assignments"][0]
        intent = response["route"].get("choice", {}).get("intent")
        print(course, response["run_id"], intent, coordinator["source"], response["status"], flush=True)
        assert coordinator["source"] == "gemini_router" and coordinator["status"] == "completed"
        assert coordinator["model_requests"] > 0
        return response

    if not course:
        start = ask("我還不確定方向，先不要推薦課程，可以陪我從日常經驗找出興趣嗎？")
        assert start["intent"] == "explore" and not start["matches"] and start["answer"]
        follow = ask("上次幫社團畫活動報名人數的趨勢圖很有趣。我想練習視覺化，這週只有半小時，先不要選課，給我一個小練習。")
        assert follow["session_id"] == start["session_id"]
        assert "每週" not in follow["goal"] and follow["action"]
        expect(page.locator(".goal-sheet")).to_contain_text(follow["action"])
        assert follow["intent"] == "explore" and not follow["matches"] and follow["goal"]
        expect(page.locator("#advisor-handoff-goal")).to_have_value(follow["goal"])
        expect(page.get_by_role("button", name="記下目標與下一步")).to_be_enabled()
        print("LIVE_PASS exploration", flush=True)
        return
    result = ask(question)
    assert result["status"] == "integrated" and result["goal"]
    expect(page.locator("#advisor-handoff-goal")).to_have_value(result["goal"])
    if passed:
        assert not any(item["title"] == course for item in result["matches"])
        assert any(item["title"] == course and item["reason"] == "已回報通過"
                   for item in result.get("excluded", []))
        expect(page.locator(".shared-agent-turns")).to_contain_text("已回報通過")
        expect(page.get_by_role("button", name="試排" + course, exact=True)).to_have_count(0)
        ask("我學過 C++，想把剛剛推薦的那門課排進下學期，先讓我看預覽。")
        expect(page.locator(".shared-agent-turns li").last).to_contain_text("不重複排入")
    else:
        assert [item["title"] for item in result["matches"]] == [course]
        ask("我想把剛剛推薦的那門課排進下學期，先讓我看預覽。")
        outcomes = page.locator(".planner-selected-outcomes")
        expect(outcomes).to_contain_text(course, timeout=15000)
        expect(outcomes).to_contain_text(result["goal"])
        expect(outcomes).to_contain_text("已排入")
        expect(page.get_by_text("候選尚未保存。", exact=True)).to_be_visible()
        print(outcomes.inner_text().split(course)[-1][:32], flush=True)
    print("LIVE_PASS", course, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Requires local records with graphics passed and data mining available.")
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--case", choices=["all", "passed", "preview", "explore"], default="all")
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge")
        page = browser.new_page(viewport={"width": 1440, "height": 960})
        base = "http://127.0.0.1:8765"
        try:
            if args.case in ("all", "explore"):
                verify(page, base, "", "", passed=False)
            if args.case in ("all", "preview"):
                verify(page, base, "資料探勘", "我想從購物資料找出消費模式，請只推薦一門資料探勘相關的課。", passed=False)
            if args.case in ("all", "passed"):
                verify(page, base, "計算機圖學", "我喜歡做可以用滑鼠轉動的 3D 場景，想自己寫程式做出來。可以推薦一門適合的課嗎？", passed=True)
        except Exception:
            print("LIVE_FAIL", flush=True)
            raise
        finally:
            browser.close()
