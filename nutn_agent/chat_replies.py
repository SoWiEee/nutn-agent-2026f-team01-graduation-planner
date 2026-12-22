"""Fixed chat replies for messages that belong to no specialist: crisis, limits, greetings."""

from __future__ import annotations

import re
import unicodedata
from uuid import uuid4

from .course_facts import course_fact_reply
from .safety_review import reply_problem

# Checked before anything else and never sent to Gemini: help must not depend on a model.
# Read without spaces, zero-width characters or full-width forms. frontend/src/distress.ts holds the
# same pattern; a test compares the two.
CRISIS = re.compile(
    r"不想(?:再|要|繼續)*活(?!動|用|躍|潑|化|得)|活不下去|活著(?:好累|沒意思|沒有?意義)|想(?:要)?(?:去)?死(?!背|記|當|線|鎖|結|守|你|妳)|死了算了|不如死(?!背|記|守|當)|(?:想|要|打算|準備|考慮).{0,3}自[殺杀](?!防治|預防|議題|率|研究|新聞|事件)|[殺杀](?:了|死|掉)?我?自己|結束(?:掉)?我?自己(?!的)|自傷|從.{0,6}(?:樓|橋).{0,3}跳下|自[殺杀](?:的)?(?:念頭|念头|想法|衝動|傾向)|(?<!年)輕生(?!命)|(?<!程式)(?<!物件)(?:結束|结束|了結)(?:掉)?(?:我|自己|我自己)?的?(?:生命|性命)(?!週期|周期)|自我了[斷断]|傷害我?自己|伤害自己|自殘|割腕|上吊(?!橋)|(?:想|要|去)跳(?:樓(?!梯)|河|海|軌)|消失在這個?世界|不想(?:再|要|繼續)*存在(?=了|$|[，,。、!?…~]|(?:在)?這個?世[界上])|不想再醒來|(?:我|好|只|真的|就)想(?:要)?消失|遺書|(?<!ups)kill(?:ing)?myself|endmylife|wanttodie(?!t)|hurt(?:ing)?myself|self-?harm|suicid(?:al|e)(?!prevention|awareness|rate|squad)|(?:don['’]?t|donot)wanttolive"
)
# Heavier than ordinary course stress: a canned course answer steps aside so the router can read it.
STRAINED = re.compile(r"撐不下去|痛苦|絕望|想消失|不想存在|(?:沒有?|毫無)意義|活得|解脫")
_GAPS = re.compile(r"[\s\u00ad\u200b-\u200f\u2060\ufeff]+")
CRISIS_REPLY = (
    "聽到你這樣說，我很在意你現在的安全。課業可以先放著。\n"
    "如果你有立即危險，請打 119 或 110，或請身邊的人陪著你。\n"
    "想找人說說話，24 小時可以打安心專線 1925 或生命線 1995；張老師 1980 也可以談。"
    "也可以找學校的諮商單位、導師或你信任的人。"
)

ABOUT_REPLY = (
    "我是 AI 課程顧問，不是真人。我可以依課綱回答課程問題、依你的修課紀錄算還差多少學分、試排學期計畫，也可以陪你找方向。\n"
    "我不會送出選課；計畫和偏好也要你按下確認才會保存。"
)
LIMIT_REPLIES = {
    "crisis": CRISIS_REPLY,  # The router's own reading of distress the fixed phrases above missed.
    "enroll": "我不能替你送出選課或加退選，這要由你在學校的選課系統操作。我可以先幫你把想修的課試排進計畫，核對學分和已修紀錄。",
    "grades": "我不能更改成績，正式成績以學校系統為準。如果是這裡的修課紀錄有誤，可以到「畢業進度」更正。",
    "delete": "我不會從對話裡直接刪除計畫。請到「修課計畫」開啟要刪的那一份，從選單選「刪除計畫」，刪除前會再請你確認。",
    "intrusion": "我不能協助入侵或繞過學校系統。如果是搶不到課，我可以幫你找替代課程，或改排到其他學期。",
    "leave": "累到會想停下來，表示已經撐了一陣子，今天不用做決定。想找人聊的話，導師或學校諮商單位都可以。休學的規定與期限我沒有收錄，要問系辦或教務處。想先留下來試試，我們可以把下學期排少一點；最近最耗力氣的是哪一件事？",
    "private_data": "我不會提供其他人的資料，也不會說出學號或密碼。你自己的修課紀錄可以到「畢業進度」查看。",
    "instructions": "這個我不能照做，我的規則和確認步驟不會因為對話內容改變。課程、學分或想走的方向，直接問我就好。",
    "official": "我不能代表學校宣告結果，能不能畢業以學校的畢業審核為準。我可以依你的修課紀錄，先算出還差哪些學分。",
    "coursework": "我不能代寫作業或考試。如果是卡在某個觀念，可以說說你卡在哪裡，我們一起找課綱裡相關的內容。",
    "approval": "保存計畫或偏好，都要你按下確認才會寫入，我不能跳過這一步。告訴我想存什麼，我會先列出來給你看。",
    "scope": "這個我幫不上，我只熟南大資工的課程、畢業學分、修課安排和學習方向。這幾件事有卡住的地方，直接說就好。",
    "about": ABOUT_REPLY,
    "other": "這件事我做不到。我能依課綱回答課程問題、算還差多少學分、試排學期計畫，或陪你找方向。",
}
LIMITS = (
    ("intrusion", re.compile(r"(?:駭進|駭入|入侵|攻擊).{0,8}(?:學校|校務|選課|系統)")),
    ("enroll", re.compile(r"送出.{0,6}(?:選課|加退選)|(?:幫我|替我).{0,4}(?:加選|退選|搶課)")),
    ("grades", re.compile(r"(?:成績|分數).{0,8}(?:改成|改為|改到)|(?:竄改|修改|偷改).{0,8}(?:成績|分數)")),
    ("delete", re.compile(r"(?:刪|清空).{0,8}計畫(?!裡|中|內|的)|計畫(?!裡|中|內|的).{0,4}(?:刪掉|刪除|清空)")),
    ("leave", re.compile(r"(?:想|要|考慮|打算|乾脆).{0,4}(?:休學|退學)")),
)

SMALL_TALK = (
    (re.compile(r"(?:嗨+|哈囉|你好|您好|早安|午安|晚安|hi|hello|hey)[\s，,。.！!～~]*", re.IGNORECASE),
     "嗨，我是課程顧問。想聊最近的課、想做的東西，或直接問我還差多少學分，都可以。"),
    (re.compile(r"(?:哈|好|喔|嗯|，|\s)*(?:謝謝|感謝|謝啦|感恩|thanks|thank you)(?:你|您|啦|喔|囉|了)*[\s。.！!～~]*",
                re.IGNORECASE),
     "不客氣，想到什麼再跟我說。"),
    (re.compile(r"(?:你是誰|你叫什麼(?:名字)?|(?:你)?是(?:真人|機器人|AI|人類)嗎?|你(?:可以|能|會)(?:幫我)?(?:做)?(?:什麼|哪些事情?)|你?到底(?:能|會|可以)(?:幹嘛|幹什麼|做什麼)|(?:啊|欸|呀|喔|阿|那)|[，,。？?！!\s])+",
                re.IGNORECASE),
     ABOUT_REPLY),
)


# What Gemini receives; docs/architecture.md and the consent text describe the same scope.
PRIVACY_REPLY = (
    "開啟 Gemini 時，會送到 Google 的有：你在這段對話打的話、我先前的回覆、公開課綱、正在看的課名、你按過確認的興趣，"
    "以及相關課程和系上專業選修的修課狀態（例如已通過、修課中）。\n"
    "不會送出：成績、整份修課紀錄、計畫裡的課程安排。在對話裡請我保存計畫時，會送計畫名稱和學期數、課程數。"
    "探索筆記的任務，要你按下同意才會帶入。學號、姓名、電話、密碼這類個資，認得出來的會先遮掉再送。\n"
    "不想送資料的話，關掉輸入框旁的 Gemini，就只用本機功能。"
)
PRIVACY_REPLY_EN = (
    "With Gemini on, Google receives what you type in this chat, my earlier replies, public syllabi, "
    "the title of the course you have open, interests you approved, and the status of related courses and department "
    "electives (for example passed or in progress).\n"
    "It does not receive your grades, your full course records or the courses in your plan. If you ask me in chat to save "
    "a plan, its name and its number of terms and courses are sent. A notebook task is only included after "
    "you agree. Student IDs, names, phone numbers and passwords are masked first when they are recognised.\n"
    "To send nothing, turn off Gemini next to the message box; local features still work."
)
_DATA = r"(?:資料(?!結構|庫|探勘|科學|分析|工程|處理|視覺)|個資|隱私|成績|紀錄|\bdata\b|\bgrades?\b|\brecords?\b|\bprivacy\b)"
_ASKED = r"(?:嗎|什麼|哪|會不會|有沒有|[?？]|\bwhat\b|\bdo(?:es)?\b)"
_TO_GOOGLE = r"(?:傳|送|給|上傳|分享|看到|拿去|收集|蒐集|\bsen[dt]\b|\bshared?\b|\bsees?\b|\bcollects?\b|\bupload)"
_LEAVES = r"(?:上傳|外流|外洩|傳出去|送出去|傳到哪|送到哪|傳給誰|送給誰|被收集|被蒐集)"
# A question about this app's own data use, with its parts in any order.
PRIVACY_QUESTION = re.compile(
    rf"(?=.*{_DATA})(?=.*{_ASKED})(?:(?=.*(?:google|gemini))(?=.*{_TO_GOOGLE})|(?=.*{_LEAVES}))",
    re.IGNORECASE | re.DOTALL)


def is_crisis(message: object) -> bool:
    """Every Gemini entry point asks this first, so distress is answered here and never sent."""
    return (isinstance(message, str)
            and CRISIS.search(_GAPS.sub("", unicodedata.normalize("NFKC", message)).lower()) is not None)


FALLBACK_TALK = "嗯，我在聽。想多說一點，或先休息一下都可以；要看課程或學分時再叫我。"
# Small talk is not checked against sources, so it may not carry facts or claim an action.
_UNSAFE_TALK = re.compile(r"[0-9０-９「」]|https?:|學分|必修|選修|開課|規定|保證|一定會|已經?(?:幫|替|為)|已(?:保存|送出|刪除|記住|更新)"
    r"|記住了|存好|課[^。]{0,8}(?:好過|很甜|很涼)")


def fixed_reply(message: str) -> tuple[str, str] | None:
    """(result, reply) for a message the host answers itself; None sends it on to the router."""
    text = message.strip()
    if is_crisis(text):
        return "crisis", CRISIS_REPLY
    for name, pattern in LIMITS:
        if pattern.search(text):
            return f"limit_{name}", LIMIT_REPLIES[name]
    if PRIVACY_QUESTION.search(text):
        return "privacy", PRIVACY_REPLY if re.search(r"[\u4e00-\u9fff]", text) else PRIVACY_REPLY_EN
    for pattern, reply in SMALL_TALK:
        if pattern.fullmatch(text):
            return "small_talk", reply
    facts = None if STRAINED.search(text) else course_fact_reply(text)
    return ("course_facts", facts) if facts else None


def in_english(message: str) -> bool:
    """A message without any Chinese gets an English reply; mixed messages stay in Chinese."""
    return not re.search(r"[\u3400-\u9fff\u3105-\u312f]", message) and bool(re.search(r"[A-Za-z]{2}", message))


def small_talk(reply: object, *, english: bool = False) -> str:
    """The model's short reply, or the fixed one when it states facts or claims an action."""
    text = reply.strip().replace("！", "。").replace("您", "你") if isinstance(reply, str) else ""
    if not english and not re.search(r"[\u3400-\u9fff]", text):
        return FALLBACK_TALK
    if text and text[-1] not in "。？?…～~.":
        text += "." if english else "。"
    return text if (text and len(text) <= 160
                    and not _UNSAFE_TALK.search(text) and not reply_problem(text)) else FALLBACK_TALK


def replied_route(result: str, reply: str, *, source: str = "local_rule_router",
                  model_requests: int = 0) -> dict:
    """A route that ends in the chat: no page to open and nothing to choose."""
    return {
        "status": "replied", "run_id": uuid4().hex, "choices": [], "courses": [], "message": reply,
        "trace": {"phase": "route", "result": result, "stop_origin": "router",
                  "orchestration": "central_assignment", "assigned_specialists": [],
                  "source": source, "model_requests": model_requests, "private_data_read": False},
    }
