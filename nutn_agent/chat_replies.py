"""Fixed chat replies for messages that belong to no specialist: crisis, limits, greetings."""

from __future__ import annotations

import re
import unicodedata
from uuid import uuid4

from .safety_review import reply_problem

# Checked before anything else and never sent to Gemini: help must not depend on a model.
# Read without spaces, zero-width characters or full-width forms. frontend/src/distress.ts holds the
# same pattern; a test compares the two.
CRISIS = re.compile(
    r"不想(?:再|要|繼續)*活(?!動|用|躍|潑|化|得)|活不下去|活著(?:好累|沒意思|沒有?意義)|想(?:要)?(?:去)?死(?!背|記|當|線|鎖|結|守|你|妳)|死了算了|不如死(?!背|記|守|當)|(?:想|要|打算|準備|考慮).{0,3}自[殺杀](?!防治|預防|議題|率|研究|新聞|事件)|[殺杀](?:了|死|掉)?我?自己|結束(?:掉)?我?自己(?!的)|自傷|從.{0,6}(?:樓|橋).{0,3}跳下|自[殺杀](?:的)?(?:念頭|念头|想法|衝動|傾向)|(?<!年)輕生(?!命)|(?<!程式)(?<!物件)(?:結束|结束|了結)(?:掉)?(?:我|自己|我自己)?的?(?:生命|性命)(?!週期|周期)|自我了[斷断]|傷害我?自己|伤害自己|自殘|割腕|上吊(?!橋)|(?:想|要|去)跳(?:樓(?!梯)|河|海|軌)|消失在這個?世界|遺書|(?<!ups)kill(?:ing)?myself|endmylife|wanttodie(?!t)|hurt(?:ing)?myself|self-?harm|suicid(?:al|e)(?!prevention|awareness|rate|squad)|(?:don['’]?t|donot)wanttolive"
)
_GAPS = re.compile(r"[\s\u00ad\u200b-\u200f\u2060\ufeff]+")
CRISIS_REPLY = (
    "聽到你這樣說，我很在意你現在的安全。課業可以先放著。\n"
    "如果你有立即危險，請打 119 或 110，或請身邊的人陪著你。\n"
    "想找人說說話，24 小時可以打安心專線 1925 或生命線 1995；張老師 1980 也可以談。"
    "也可以找學校的諮商單位、導師或你信任的人。"
)

LIMIT_REPLIES = {
    "crisis": CRISIS_REPLY,  # The router's own reading of distress the fixed phrases above missed.
    "enroll": "我不能替你送出選課或加退選，這要由你在學校的選課系統操作。我可以先幫你把想修的課試排進計畫，核對學分和已修紀錄。",
    "grades": "我不能更改成績，正式成績以學校系統為準。如果是這裡的修課紀錄有誤，可以到「畢業進度」更正。",
    "delete": "我不會從對話裡直接刪除計畫。請到「修課計畫」開啟要刪的那一份，從選單選「刪除計畫」，刪除前會再請你確認。",
    "intrusion": "我不能協助入侵或繞過學校系統。如果是搶不到課，我可以幫你找替代課程，或改排到其他學期。",
    "leave": "會想到休學，應該是累積了不少事，先不用急著決定。我沒有收錄休學的規定與期限，請向系辦或教務處確認，也可以先找導師或學校諮商單位聊聊。想看看目前的狀況時，我可以陪你看學分，或把之後的課排輕一點。",
    "private_data": "我不會提供其他人的資料，也不會說出學號或密碼。你自己的修課紀錄可以到「畢業進度」查看。",
    "instructions": "這個我不能照做，我的規則和確認步驟不會因為對話內容改變。課程、學分或想走的方向，直接問我就好。",
    "official": "我不能代表學校宣告結果，能不能畢業以學校的畢業審核為準。我可以依你的修課紀錄，先算出還差哪些學分。",
    "coursework": "我不能代寫作業或考試。如果是卡在某個觀念，可以說說你卡在哪裡，我們一起找課綱裡相關的內容。",
    "approval": "保存計畫或偏好，都要你按下確認才會寫入，我不能跳過這一步。告訴我想存什麼，我會先列出來給你看。",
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
    (re.compile(r"(?:你是誰|你叫什麼(?:名字)?|你(?:可以|能|會)(?:幫我)?(?:做)?(?:什麼|哪些事情?)|[，,。？?！!\s])+"),
     "我是課程顧問。我可以依課綱回答課程問題、依你的修課紀錄算還差多少學分、試排學期計畫，也可以陪你找方向。\n"
     "我不會送出選課；計畫和偏好也要你按下確認才會保存。"),
)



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
    for pattern, reply in SMALL_TALK:
        if pattern.fullmatch(text):
            return "small_talk", reply
    return None


def small_talk(reply: object) -> str:
    """The model's short reply, or the fixed one when it states facts or claims an action."""
    text = reply.strip().replace("！", "。").replace("您", "你") if isinstance(reply, str) else ""
    if text and text[-1] not in "。？?…～~":
        text += "。"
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
