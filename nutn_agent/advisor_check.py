"""Checks an advisor draft must pass before a student reads it."""

from __future__ import annotations

import json
import re
from typing import Any, Collection, Mapping, NamedTuple

from . import advisor_prompt
from .advisor_prompt import WANTS_ANSWER
from .grounding import SupportError
from .safety_review import reply_problem

# Source IDs belong in course_notes; one copied into the reply means nothing to a student.
CITED_ID = re.compile(r"\s*[\[［](?:(?:past:|course)[\w:-]+[,，、\s]*)+[\]］]", re.IGNORECASE)
# Writing notes returned as the reply: words about how to answer, never said to a student.
WRITING_NOTES = re.compile(
    r"繁體中文|沒有來源時|(?:制式|抽象|空泛|通用)的?(?:安慰|共情)|(?:情緒|心情)承接|主要問題|(?:這|本)輪不|回覆規則|輸出規則|輸出格式"
    r"|\b(?:host|evidence|intent|course_ids|course_notes|public_candidates|JSON|Skill|student_status)\b")


class Draft(NamedTuple):
    intent: str
    answer: str
    ids: list[str]
    notes: list[dict]
    goal: str
    action: str


def _without_questions(answer: str) -> str:
    """Drop the questions from a reply to someone who asked for a plain answer, if anything is left."""
    kept = "".join(part for part in re.findall(r"[^。！？!?\n]+[。！？!?]?\n?", answer)
                   if not part.rstrip().endswith(("？", "?"))).strip()
    return kept or answer


def read_draft(response: Any, message: str, *, needed: bool, available: Mapping[str, dict], taken: Collection[str],
               detailed: Collection[str], evidence: Mapping[str, tuple]) -> Draft:
    """The draft in the model's response; ValueError when it breaks the format or leaves the offered courses."""
    if getattr(response, "function_calls", None):
        raise ValueError("模型回傳了未授權的工具呼叫。")
    payload = json.loads((response.text or "").strip())
    if not isinstance(payload, dict) or set(payload) - {"goal", "action"} != set(advisor_prompt.DRAFT_FIELDS):
        raise ValueError("顧問回覆格式無效。")
    intent, answer, ids, notes = (payload[key] for key in advisor_prompt.DRAFT_FIELDS)
    if type(answer) is str:
        answer = CITED_ID.sub("", answer)
        if WANTS_ANSWER.search(message):
            answer = _without_questions(answer)
    if not needed:
        intent, ids, notes = "explore", [], []  # This turn was not given courses to choose from.
    if isinstance(ids, list) and isinstance(notes, list):
        # Earlier courses and index lines have no evidence IDs, so a note about one is dropped.
        notes = [note for note in notes if not (isinstance(note, dict) and (
            str(note.get("course_id")).startswith("past:")
            or note.get("course_id") in available and note["course_id"] not in detailed))]
        # A course the student already took is dropped, not treated as a broken reply.
        ids = [value for value in ids if value not in taken]
        notes = [note for note in notes
                 if not (isinstance(note, dict) and note.get("course_id") in taken)]
    if (type(answer) is not str or not 0 < len(answer.strip()) <= 1200
            or re.search(r"\[[a-zA-Z0-9_-]+\]", answer)
            or reply_problem(answer)
            or WRITING_NOTES.search(answer)
            or re.search(r"已(?:保存|提案|批准|寫入|修改|刪除|加入計畫)", answer)
            or re.search(r"(?:未提供|沒有|無法)[^。，]{0,6}(?:記憶|記住|保存)", answer)
            or intent not in {"explore", "courses"}
            or not isinstance(ids, list) or len(ids) > 5
            or any(type(value) is not str or value not in available for value in ids)
            or len(ids) != len(set(ids))
            or not isinstance(notes, list) or len(notes) > 5
            or (intent == "explore" and (ids or notes))):
        raise ValueError("顧問回覆超出公開候選或格式限制。")
    for note in notes:
        if (not isinstance(note, dict) or set(note) != {"course_id", "fact", "evidence_id"}
                or type(note["course_id"]) is not str or note["course_id"] not in ids
                or type(note["fact"]) is not str or not 0 < len(note["fact"].strip()) <= 160
                or type(note["evidence_id"]) is not str
                or note["evidence_id"] not in evidence
                or evidence[note["evidence_id"]][0] != note["course_id"]):
            raise ValueError("顧問課程說明缺少公開證據。")
    goal = payload.get("goal", "")
    if not isinstance(goal, str) or len(goal) > 80:
        goal = ""
    action = payload.get("action", "")
    if not isinstance(action, str) or len(action) > 120:
        action = ""
    # goal and action are offered as text to save, so they face the same rules.
    goal, action = ("" if reply_problem(text) else text.strip() for text in (goal, action))
    return Draft(intent, answer, ids, notes, goal, action)


def verify_reply(client, model: str, answer: str, notes: list[dict],
                 history: list[dict], message: str, interests: list[str], public: list[dict],
                 goal: str = "", action: str = "", responses: list | None = None,
                 index: list[str] | None = None) -> None:
    """One bounded check across the conversational reply and all course notes."""
    from google.genai import types

    data = {"earlier_user_messages": [row["text"] for row in history if row["role"] == "user"],
            "latest_user_message": message, "approved_interests": interests,
            "public_candidates": public, **({"course_index": index} if index else {}), "host_write_results": [],
            "answer": answer, "course_notes": notes, "goal": goal, "action": action}
    response = client.models.generate_content(
        model=model, contents=json.dumps(data, ensure_ascii=False),
        config=types.GenerateContentConfig(
            system_instruction=advisor_prompt.REVIEW,
            response_mime_type="application/json",
            response_json_schema=advisor_prompt.REVIEW_SCHEMA,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True)))
    if responses is not None:
        responses.append(response)
    if getattr(response, "function_calls", None):
        raise SupportError("Reply verifier returned a tool call.", code="format_invalid")
    try:
        payload = json.loads((response.text or "").strip())
    except (ValueError, TypeError):
        raise SupportError("Reply verifier returned invalid JSON.", code="format_invalid") from None
    if not isinstance(payload, dict) or set(payload) != {"verdict"} or type(payload["verdict"]) is not str or payload["verdict"] not in {
            "supported", "unsupported", "uncertain"}:
        raise SupportError("Reply verifier returned an invalid verdict.", code="format_invalid")
    if payload["verdict"] != "supported":
        raise SupportError("Advisor reply lacks verified support.",
                           verification={"verdict": payload["verdict"]})
