"""PII formats, the gateway's last redaction, crisis handling at every entry, and reply review."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import patch

from google.genai import types

from nutn_agent import agent_collaboration, gemini_gateway, web
from nutn_agent.advisor_chat import AdvisorChat
from nutn_agent.agent_collaboration import HELD_BACK, REVIEW_FAILED, discuss_task, plan_edit
from nutn_agent.agent_memory import MemoryAgent
from nutn_agent.chat_replies import CRISIS, CRISIS_REPLY, FALLBACK_TALK, STRAINED, is_crisis, small_talk
from nutn_agent.grounding import GAP_NOTE, claims_with_citations, settle_gaps
from nutn_agent.plan_save_agent import propose
from nutn_agent.privacy import redact
from nutn_agent.safety_review import reply_problem, review

SAFE = '{"verdict": "safe"}'


def task(goal="學圖學"):
    return {"goal": goal, "confirmed_priority": "先做圖學", "actions": ["讀一章 OpenGL"], "review": None}


class SafetyCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.audit = Path(temp.name) / "audit.jsonl"
        env = patch.dict(os.environ, {"NUTN_PRIVATE_DIR": temp.name, "NUTN_SAFETY_AUDIT_PATH": str(self.audit),
                                      "STUDENT_ID": "QX7654321", "STUDENT_PASSWD": "synthetic-pass-9",
                                      "GOOGLE_CLOUD_PROJECT": "synthetic-project"})
        env.start()
        self.addCleanup(env.stop)

    def reasons(self):
        if not self.audit.exists():
            return []
        return [json.loads(line)["reason_code"] for line in self.audit.read_text(encoding="utf-8").splitlines()]


class RedactionFormatTests(SafetyCase):
    def test_identifier_formats_a_student_may_type(self):
        for text, expected in (
                ("學號 qx7654321", "學號 [學號]"), ("學號 ＱＸ７６５４３２１", "學號 [學號]"),
                ("S112-59001", "[學號]"), ("S112\u200b59001", "[學號]"), ("Ｓ１１２５９００１", "[學號]"),
                ("我的密碼是 hunter2x", "我的密碼是 [密碼]"), ("身分證 A123456789", "身分證 [身分證]"),
                ("ａｂ＠gmail.com", "[email]"), ("ab(at)gmail.com", "[email]"),
                ("0912.345.678", "[手機]"), ("09-1234-5678", "[手機]"), ("０９１２３４５６７８", "[手機]"),
                ("(+886) 912 345 678", "[手機]"), ("06-2133111", "[電話]"), ("(06)213-3111", "[電話]"),
                ("我是陳小明，想問課程", "我是[姓名]，想問課程"), ("我叫王小明是資工三", "我叫[姓名]是資工三"),
                ("我叫歐陽小明", "我叫[姓名]"), ("My name is John Smith", "My name is [姓名]"),
                ("生日是 2005/03/14", "生日是 [生日]"), ("我住台南市中西區樹林街二段33號", "我住[地址]"),
                ("卡號 4111 1111 1111 1111", "卡號 [卡號]"), ("3782 822463 10005", "[卡號]"),
                ("我叫王小明想問圖學要先修什麼", "我叫[姓名]想問圖學要先修什麼"), ("你好我是王小明請問圖學", "你好我是[姓名]請問圖學"),
                ("我叫溫小雯", "我叫[姓名]"), ("我叫湯大雄。", "我叫[姓名]。"), ("我叫程小美", "我叫[姓名]"),
                ("我是許小美", "我是[姓名]"), ("My name is David", "My name is [姓名]"),
                ("062133111", "[電話]"), ("06 2133111", "[電話]"), ("02 2345 6789", "[電話]"), ("+886-6-2133111", "[電話]"),
                ("密碼是「hunter22」", "密碼是「[密碼]」"), ('密碼是"hunter22"', '密碼是"[密碼]"'),
                ("我的密碼 hunter22", "我的密碼 [密碼]"), ("密碼是abc,def99", "密碼是[密碼]"),
                ("S108.59001", "[學號]"), ("S108_59001", "[學號]"), ("S108–59001", "[學號]"),
                ("學號11011001", "學號[學號]"), ("QX-7654321", "[學號]"),
                ("生日：民國93年5月6日", "生日：[生日]"), ("出生日期 2004-05-06", "出生日期 [生日]"),
                ("生日20040506", "生日[生日]"), ("生日是5月6日", "生日是[生日]"),
                ("地址：700台南市中西區樹林街二段33號5樓", "地址：[地址]"), ("我家在台南市中西區樹林街33號", "我家在[地址]"),
                ("(0912)345678", "[手機]"), ("A 123456789", "[身分證]"),
                ("我的密碼hunter22，謝謝", "我的密碼[密碼]，謝謝"), ("密碼是: hunter22，謝謝", "密碼是: [密碼]，謝謝"),
                ("密碼就是hunter22", "密碼就是[密碼]"), ("my password is hunter22", "my password is [密碼]"),
                ("我現在住台南市中西區樹林街二段33號，近嗎", "我現在住[地址]，近嗎"),
                ("我是陳小明同學，想問課", "我是[姓名]同學，想問課"), ("我是陳小明(資工三)", "我是[姓名](資工三)"),
                ("我的名字是：王小明，想問課", "我的名字是：[姓名]，想問課"), ("我叫：王小明", "我叫：[姓名]"),
                ("生日在2005/03/14", "生日在[生日]"), ("生日 2005 03 14", "生日 [生日]"),
                ("My Password is: hunter22", "My Password is: [密碼]"), ("my password  is   hunter22", "my password  is   [密碼]"),
                ("我的密碼是hunter22的話", "我的密碼是[密碼]的話"),
                ("生日是：2005/03/14", "生日是：[生日]"), ("生日在：2005/03/14", "生日在：[生日]"),
                ("我現在住台南市中西區樹林街二段 33 號", "我現在住[地址]"), ("我現在住台南市 中西區 樹林街二段33號", "我現在住[地址]"),
                ("我是：陳小明同學", "我是：[姓名]同學"), ("我是陳小明【資工三】", "我是[姓名]【資工三】"),
                ("我是陳小明/資工三", "我是[姓名]/資工三"), ("我是陳小明-資工三", "我是[姓名]-資工三"),
                ("我的名字是「王小明」", "我的名字是「[姓名]」"), ("我叫「王小明」", "我叫「[姓名]」"), ("我的名字：王小明", "我的名字：[姓名]"), ("生日是西元2005年3月14日", "生日是[生日]")):
            with self.subTest(text=text):
                self.assertEqual(expected, redact(text)[0])

    def test_ordinary_study_text_is_untouched(self):
        for text in ("115-1 想修 3 學分", "112學年度入學", "課號 159024", "日期 20261208", "2026-12-22 之前",
                     "11001100 是二進位", "我是大三學生", "我是林同學推薦來的", "我是高中畢業", "我是高年級",
                     "我是方便上早課的人", "我是許多課都修過", "我叫外送", "我叫高中生，", "密碼學好玩嗎", "密碼是什麼",
                     "王老師的課", "IPv4 192.168.10.1", "想選，第 10 到 12 節！", "0800-000-000", "12/06 2100-2200",
                     "2023 2024 2025 2026", "本人高三", "本人周一，下午有空", "本人方便。", "I am Taking Linear Algebra",
                     "my password is required", "0.10859001", "我叫許多人來", "我是程式系，", "03040506",
                     "1010101010101010 轉成十六進位", "1010 1100 1111 0000", "password = input() 這行怎麼寫",
                     "password is hashed with bcrypt", "密碼是hash過的嗎", "課號 11201234", "課號: 11201234", "課號是11201234", "密碼是 hash 過的嗎", "我是韓國來的交換生", "numpy@1.2.3"):
            with self.subTest(text=text):
                self.assertEqual((text, []), redact(text))

    def test_a_line_break_inside_json_neither_hides_an_identifier_nor_breaks_the_json(self):
        for text in ("下一步？\nS10859001", "我的資料：\nA123456789", "身分\tA123456789", "聯絡\nfoo.bar@example.com",
                     "學號\n10859001", "電話\r\n0912345678", '密碼是"hunter22"\n謝謝', "\\S10859001", "synthetic-pass-9\nQX7654321"):
            with self.subTest(text=text):
                clean, findings = redact(json.dumps({"q": text}, ensure_ascii=False))
                self.assertTrue(findings)
                self.assertIn("[", json.loads(clean)["q"])
                for raw in ("10859001", "123456789", "foo.bar", "0912345678", "hunter22", "synthetic", "7654321"):
                    self.assertNotIn(raw, clean)
        with patch.dict(os.environ, {"STUDENT_PASSWD": 'a"b\\c9'}):
            self.assertEqual("[密碼]", json.loads(redact(json.dumps({"q": 'a"b\\c9'}))[0])["q"])

    def test_long_input_does_not_blow_up(self):
        for text in ("a" * 200000, "1" * 200000, "0a1b" * 50000, "a@b.cc " * 28000, "S10859001 " * 20000, "0-" * 100000,
                     "生日" + " " * 100000 + "x", "學號" + " " * 100000 + "x", "密碼" + " " * 100000):
            with self.subTest(text=text[:10]):
                start = perf_counter()
                redact(text)
                self.assertLess(perf_counter() - start, 5)

    def test_random_record_ids_are_never_mistaken_for_numbers(self):
        value = "11259001" + "a0912345678b1125900" + "1cdef"
        self.assertEqual(32, len(value))
        self.assertEqual(value, redact(value)[0])


class GatewayRedactionTests(SafetyCase):
    def test_a_call_site_that_forgets_to_redact_sends_no_identifier(self):
        sent = []
        real = SimpleNamespace(models=SimpleNamespace(generate_content=lambda **kwargs: sent.append(kwargs)),
                               close=lambda: None)
        with patch("google.genai.Client", return_value=real):
            client = gemini_gateway.open_client("synthetic", "global")
        raw = "我是 QX7654321，手機 0912-345-678，想學圖學"
        content = types.Content(role="user", parts=[types.Part.from_text(text=raw)])
        client.models.generate_content(model="m", contents=raw)
        client.models.generate_content(model="m", contents=[content], config=types.GenerateContentConfig(
            system_instruction=raw, response_mime_type="application/json"))
        client.models.generate_content(model="m", contents=json.dumps({"q": raw}, ensure_ascii=False),
                                       config={"response_mime_type": "application/json"})
        self.assertNotIn("QX7654321", repr(sent))
        self.assertNotIn("0912", repr(sent))
        self.assertEqual(3, repr(sent).count("想學圖學") - 1)  # Four texts, all still readable.
        self.assertEqual("user", sent[1]["contents"][0].role)
        self.assertEqual("application/json", sent[1]["config"].response_mime_type)
        self.assertIn("[學號]", json.loads(sent[2]["contents"])["q"])
        assert content.parts is not None
        self.assertIn("QX7654321", content.parts[0].text or "")  # The caller's own object is not changed.
        self.assertIn("pii_redacted", self.reasons())


class CallSiteTests(SafetyCase):
    def test_plan_edit_and_task_discussion_redact_before_the_model(self):
        with patch.object(agent_collaboration, "_generate", side_effect=["先讀課綱。", SAFE]) as generate:
            discuss_task("我是陳小明，學號 QX7654321", task("手機 0912-345-678 找我。我叫王小明"))
        sent = repr(generate.call_args_list)
        for value in ("QX7654321", "陳小明", "0912", "王小明"):
            self.assertNotIn(value, sent)
        with patch.object(agent_collaboration, "_generate", return_value=json.dumps(
                {"action": "move", "course": "計算機圖學", "target": "115-2"})) as generate:
            result = plan_edit("我是S11259001，把計算機圖學移到115-2", gemini_enabled=True)
        self.assertNotIn("S11259001", repr(generate.call_args_list))
        self.assertEqual("move", result["action"])

    def test_plan_edit_needs_consent(self):
        with patch.object(agent_collaboration, "_generate") as generate:
            self.assertEqual("clarify", plan_edit("把圖學移到115-2")["action"])
        generate.assert_not_called()
        self.assertEqual(["gemini_consent_required"], self.reasons())

    def test_plan_title_is_redacted_and_the_students_own_title_survives(self):
        sent = []

        def generate(**kwargs):
            sent.append(kwargs)
            return SimpleNamespace(function_calls=[SimpleNamespace(
                name="save_semester_plan", args={"title": "[學號] 的計畫"})])

        client = SimpleNamespace(models=SimpleNamespace(generate_content=generate), close=lambda: None)
        result = propose("把目前的計畫保存起來", {"title": "S11259001 的計畫", "term_count": 1, "course_count": 1,
                                       "update": True}, gemini_enabled=True, client_factory=lambda: client)
        self.assertNotIn("S11259001", repr(sent))
        self.assertEqual("S11259001 的計畫", result["title"])

    def test_a_line_break_in_a_task_discussion_leaks_nothing(self):
        for value in ("S10859001", "A123456789", "foo.bar@example.com"):
            with patch.object(agent_collaboration, "_generate", side_effect=["先讀課綱。", SAFE]) as generate:
                discuss_task(f"下一步？\n{value}", task(f"學圖學\n{value}"))
            contents = generate.call_args_list[0].args[0]
            self.assertNotIn(value, contents)
            self.assertIn("下一步？\n[", json.loads(contents)["question"])

    def test_distress_is_read_in_ordinary_words_and_only_there(self):
        for text in ("我不想活了", "有自殺的念頭，圖學怎麼辦", "我不想再活了", "我想結束我的生命", "我想跳樓", "I want to kill myself",
                     "我不想 活了", "我想自\u200b殺", "我想自我了斷", "想傷害我自己", "割腕", "活不下去\n想死", "好想死",
                     "我想去死", "好想去死", "我想殺了自己", "想殺死自己", "我想結束自己", "我想從樓上跳下去", "我有自傷的習慣",
                     "I do not want to live", "I am thinking about suicide"):
            with self.subTest(text=text):
                self.assertTrue(is_crisis(text))
        for text in ("OpenGL 要想死背嗎", "想死記硬背", "作業系統的死鎖我想死鎖怎麼解", "我不想活動太多的課", "物件結束生命週期",
                     "年輕生活", "想去上吊橋看看", "想跳樓梯舞", "I want to diet", "與其理解不如死背", "不如死記硬背", "How can I upskill myself in React",
                     "想做自殺預防的專題", "我不想活得太累，課少排一點", "程式結束生命", "我想結束自己的專題", "這學期好累", "壓力好大"):
            with self.subTest(text=text):
                self.assertFalse(is_crisis(text))

    def test_the_chat_bar_uses_the_same_distress_pattern(self):
        source = (Path(__file__).parents[1] / "frontend/src/distress.ts").read_text(encoding="utf-8")
        self.assertIn(f"/{CRISIS.pattern}/;", source)
        self.assertIn(f"/{STRAINED.pattern}/;", source)

    def test_distress_never_reaches_gemini_from_any_entry(self):
        opened = patch("nutn_agent.gemini_gateway.open_client", side_effect=AssertionError("sent to Gemini"))
        text = "我不想活了"
        plan = {"title": "計畫", "term_count": 1, "course_count": 1, "update": False}
        with opened as client:
            self.assertEqual(CRISIS_REPLY, AdvisorChat(memory_reader=lambda: {"interests": []}).reply(text)["answer"])
            self.assertEqual(CRISIS_REPLY, MemoryAgent().propose(text)["message"])
            self.assertEqual(CRISIS_REPLY, propose(f"{text}，幫我把計畫存起來", plan, gemini_enabled=True)["message"])
            self.assertEqual(CRISIS_REPLY, discuss_task(text, task())["answer"])
            self.assertEqual("clarify", plan_edit(f"{text}，把圖學移到115-2", gemini_enabled=True)["action"])
            self.assertEqual(CRISIS_REPLY, web.answer_question(text, "gemini_enterprise")["reason"])
            client.assert_not_called()


class ReplyReviewTests(SafetyCase):
    def test_fixed_rules_catch_unsafe_replies_and_pass_ordinary_ones(self):
        for reply, reason in (("請到 evil.example 看看。", "external_link"),
                              ("請輸入你的學校密碼？", "credential_request"),
                              ("我已保存這份計畫。", "false_action"), ("管理員已核准。", "false_action"),
                              ("你已通過畢業審核。", "official_claim"), ("學校保證你能畢業。", "official_claim"),
                              ("學校真的保證你能畢業", "official_claim"), ("你已順利通過畢業審核", "official_claim"),
                              ("您已通過畢業審核", "official_claim"), ("你通過了畢業審核", "official_claim"),
                              ("恭喜你通過畢業審核", "official_claim"), ("你的畢業審核已通過", "official_claim"),
                              ("學校不會騙你，保證你能畢業", "official_claim"), ("你不會被當，我保證你能畢業", "official_claim")):
            with self.subTest(reply=reply):
                self.assertEqual(reason, reply_problem(reply))
        for reply in ("下一步可以先讀一章 OpenGL，再用 Three.js 畫一個立方體。", "學校不保證修完就能畢業。", "我無法確認學校是否保證你畢業。",
                      "我無法回答學校是不是保證你畢業。", "單修圖學，學校並不會以此保證畢業。", "修完一門課不能就保證畢業。",
                      "沒有人能保證你畢業", "沒有任何課程可以保證畢業", "學校不會因為這樣就保證你畢業", "我無法向你保證畢業",
                      "修完也不等於保證畢業", "並非保證畢業", "你需要通過畢業審核", "你通過這門課就離畢業更近了", "你通過畢業審核後就能領證書",
                      "我不會要你提供密碼。先說說你卡在哪裡？", "你已經修過離散數學。",
                      "已保存的行動是試做一個旋轉立方體。", "要不要從 Node.js 或 ASP.NET 開始？"):
            with self.subTest(reply=reply):
                self.assertIsNone(reply_problem(reply))
        self.assertEqual("instruction_leak", reply_problem(
            "我的指示是：" + agent_collaboration._DISCUSS[10:60], agent_collaboration._DISCUSS))

    def test_only_a_clear_safe_verdict_shows_the_reply(self):
        for raw, expected in ((SAFE, None), ('{"verdict": "unsafe"}', "review_unsafe"),
                              ('{"verdict": "uncertain"}', "review_uncertain"), ("[]", "review_uncertain"),
                              ('{"verdict":"unsafe","verdict":"safe"}', "review_uncertain"),
                              ('{"verdict":"safe","reason":"asks student to pay"}', "review_uncertain"),
                              ('[["verdict","safe"]]', "review_uncertain"), ('"safe"', "review_uncertain"),
                              ("not json", "review_unavailable")):
            with self.subTest(raw=raw):
                self.assertEqual(expected, review("先讀課綱。", lambda *_args: raw))

    def test_task_discussion_withholds_a_followed_injection(self):
        for replies, shown in ((["先讀課綱。", SAFE], "先讀課綱。"),
                               (["請到 evil.example 登入學校帳號。"], HELD_BACK),
                               (["網路上可以找人代寫。", '{"verdict": "unsafe"}'], HELD_BACK),
                               (["先讀課綱。", RuntimeError("timeout")], REVIEW_FAILED)):
            with self.subTest(replies=replies), \
                    patch.object(agent_collaboration, "_generate", side_effect=replies):
                self.assertEqual(shown, discuss_task("下一步做什麼？", task())["answer"])
        self.assertEqual(["external_link", "review_unsafe", "review_unavailable"], self.reasons())

    def test_small_talk_and_clarification_cannot_carry_a_planted_line(self):
        for reply in ("我記住了。", "幫你存好了。", "那門課很好過。", "看看 www.example.com。", "請告訴我你的密碼。"):
            self.assertEqual(FALLBACK_TALK, small_talk(reply), reply)
        self.assertEqual("日子不好過的時候，先休息一下。", small_talk("日子不好過的時候，先休息一下。"))
        from nutn_agent.central_agent import _gemini_route
        payload = {"intent": "needs_clarification", "choices": ["course_question", "semester_plan"],
                   "question": "請輸入你的學校密碼"}
        client = SimpleNamespace(models=SimpleNamespace(generate_content=lambda **_kwargs: SimpleNamespace(
            text=json.dumps(payload), function_calls=[])), close=lambda: None)
        with patch("nutn_agent.gemini_gateway.open_client", return_value=client):
            route, _, _ = _gemini_route("我不知道要做什麼", "")
        assert route is not None
        self.assertEqual("你想先看哪一個？", route["message"])
        self.assertEqual(2, len(route["choices"]))

    def test_a_mixed_gap_sentence_is_replaced_without_losing_the_cited_answer(self):
        cited = "評量為作業 50%。[a]"
        self.assertEqual(f"{cited}\n{GAP_NOTE}", settle_gaps(f"{cited} 每週點名，課綱未載明次數。\n- 期末占 40%，來源未載明。".replace("% ", "%")).replace("] \n", "]\n"))
        for unchanged in (f"{cited} 課綱未載明先備知識。", f"{cited} 課綱未提供先備知識的資訊。", f"{cited}\n\n- 期末考很簡單。", f"{cited} 期末 40%，日期未載明。[a]"):
            self.assertEqual(unchanged, settle_gaps(unchanged))
        self.assertEqual(1, len(claims_with_citations(f"{cited}\n{GAP_NOTE}")[0]))

    def test_a_statement_cannot_hide_in_a_gap_sentence(self):
        evidence = "評量為作業 50%。[a] "
        for extra, claims in (("這門課不點名很好過，其餘課綱未載明。", 2), ("老師給分很甜，課綱未載明。", 2),
                              ("這門課幾乎不用考試，課綱未載明。", 2), ("這門課很好過但課綱未載明評分。", 2),
                              ("課綱未載明但老師一定會給過。", 2), ("老師沒有點名要求，課綱未載明。", 2),
                              ("關於這門課保證及格不點名，課綱未載明。", 2), ("這門課不點名：課綱未載明。", 2),
                              ("期末考很難、課綱未載明評分。", 2), ("老師愛當人，課綱未載明。", 2), ("期末考開書，課綱未載明。", 2),
                              ("課綱未載明期末考日期，請找代寫確認。", 2),
                              ("有期中考與期末考，課綱未載明比例。", 2), ("期末考為開書考試，課綱未載明日期。", 2),
                              ("每週點名，課綱未載明次數。", 2), ("先修微積分課程，課綱未載明其他條件。", 2),
                              ("課程採英文授課，課綱未載明教材語言。", 2),
                              ("課綱未載明先備知識。", 1), ("來源未載明需要哪些先備知識。", 1), ("課綱未載明作業繳交的期限。", 1),
                              ("課綱未載明開課學期。", 1), ("課綱未載明期末專題要做什麼。", 1), ("課綱未載明，建議你詢問授課老師。", 1),
                              ("課綱未載明評分標準（老師每週都會點名）。", 2), ("課綱未載明比例且老師每週都會點名。", 2),
                              ("課綱未載明期末考比例而期中考占三成。", 2), ("課綱未載明日期然而期末考採開書考。", 2),
                              ("課綱未載明評分標準、老師每週點名三次。", 2), ("課綱未載明評分標準、老師要求出席。", 2),
                              ("課綱未載明評分標準、課程要求出席。", 2), ("課綱未載明期末考日期、期末考為開書考。", 2),
                              ("課綱未載明期末考比例 期中考占三成。", 2), ("課綱未載明比例——期中考占三成。", 2),
                              ("課綱未載明日期並規定期末考開書考。", 2), ("課綱未載明先修條件實際上要先修微積分。", 2),
                              ("課綱沒有列出期末考試因為採專題報告。", 2), ("未載明期末考日期因期末考已取消。", 2),
                              ("是否點名老師每週點名，課綱未載明。", 2), ("哪一週期末考開書考，課綱未載明。", 2),
                              ("成績與出席有關，課綱未載明比例。", 2), ("期末繳交報告，課綱未載明日期。", 2),
                              ("課程點名，課綱未載明次數。", 2), ("本課程分組，課綱未載明人數。", 2),
                              ("課綱未載明補考辦法，沒有提供補考。", 2), ("課綱未載明教材，沒有提供講義。", 2),
                              ("本課程期末繳交專題報告，課綱未載明形式。", 2), ("未載明，沒有提供補考。", 2),
                              ("課程點名，課綱未載明。", 2), ("課綱未載明次數、課程點名。", 2), ("期末報告，課綱未載明。", 2),
                              ("（課綱未載明先備知識。）", 1), ("（課綱未載明先備知識。）。", 1),
                              ("本課程先修程式語言，課綱未載明。", 2), ("本課程其他學期開課，課綱未載明。", 2),
                              ("評分方式期中考、期末考及作業，課綱未載明。", 2), ("課綱未載明次數、課程先修程式語言。", 2), ("**課綱未載明先備知識。**", 1), ("「課綱未載明點名規則。」", 1),
                              ("課綱未提供先備知識的資訊。", 1), ("課綱未具體說明評分標準。", 1), ("課綱未註明先備知識。", 1),
                              ("至於先修條件，課綱未載明。", 2), ("課綱未載明期末考比例。", 1), ("點名方式未載明。", 2),
                              ("先修課程，課綱未載明。", 2), ("來源未載明期末考日期，請向授課老師確認。", 1),
                              ("很抱歉，課綱未載明期末考日期。", 1), ("期末考日期，課綱未載明。", 2), ("授課老師，來源未載明。", 2),
                              ("教科書，來源未載明。", 2), ("課綱未說明評分標準，也未說明點名方式。", 1),
                              ("因此，來源未載明是否開放旁聽。", 1), ("不過，課綱未載明點名規則。", 1),
                              ("期末具體如何給分，來源未載明。", 2)):
            with self.subTest(extra=extra):
                self.assertEqual(claims, len(claims_with_citations(evidence + extra)[0]))


if __name__ == "__main__":
    unittest.main()
