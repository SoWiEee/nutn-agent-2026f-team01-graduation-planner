"""Short-lived advisor conversation using the checked-in Skill and public course evidence."""

from __future__ import annotations

import hashlib
import re
from threading import Lock
from time import monotonic
from uuid import uuid4
from typing import Any

from . import advisor_prompt, course_dossier, gemini_gateway, safety_audit
from .advisor_check import Draft, read_draft, verify_reply
from .advisor_prompt import SKILL_VERSION
from .chat_replies import CRISIS_REPLY, in_english, is_crisis
from .course_recommendation import avoids_exams, avoids_homework, grading_candidates, interest_matches, wants_courses
from .course_dossier import CourseBrief
from .grounding import SupportError
from .past_offerings import current_term, past_elective_candidates, usual_semester
from .past_corpus import exam_free, grading_text, homework_free
from .agent_routing import course_titles, named_courses
from .course_facts import full_course_names
from .preferences import read_interest


SESSION_TTL_SECONDS = 900
HISTORY_ENTRIES = 12
# Projects and internships are arranged with a teacher, so they are not offered as an easy pick.
NOT_CHOSEN = {"畢業專題實作(一)", "畢業專題實作(二)", "業界實習(一)", "業界實習(二)"}
ADVISOR_TIMEOUT_MS = 60000
MAX_SESSIONS = 32
COURSE_REQUEST = re.compile(r"課程|課綱|選課|修課|學分|先修|開課|比較|推薦|排課|哪些課|有什麼課|找課")
# 「先不要推薦課程」 mentions courses to say this turn is not about them.
NOT_NOW = re.compile(r"(?:不要|不用|不想|別)(?:再|先|急著)?[^，。；！？\s]{0,4}(?:推薦|選課|選修|課程|排課|找課)[^，。；！？\s]{0,4}|先不(?:選課|談課|看課)")
CORRECTION = re.compile(r"不喜歡|沒興趣|不感興趣|不想(?:學|走|做|選|修)|不要(?:再)?(?:學|選|修|看|走)|改成|改看|改學|更正")
FOLLOW_UP = re.compile(r"那門|這門|第二門|剛才|前面|上一|那些|這些|它")


# 「為什麼是這門」「推薦的理由」; 「為什麼是必修」 asks about the course itself. Naming a suggested course also counts.
ASKS_WHY = re.compile(
    r"為(?:什麼|何|啥)(?:你)?(?:會|要)?(?:是(?:[這那](?:一|幾|兩|三|些)?[門堂個]|這些|那些|它)|選(?!修)|推薦|推|挑|給我)"
    r"|(?:推薦|選|挑)[^，。？?]{0,6}(?:理由|原因)|理由(?:呢|是什麼)?[？?]"
    r"|\bwhy\b.{0,24}\b(?:this|that|these|those) (?:one|course|class)|\bwhy\b.{0,24}\b(?:these|those|recommend|suggest|pick|choose)\b",
    re.IGNORECASE)
FALLBACK = "Gemini 暫時無法回應；這輪沒有取得顧問建議。可先查看本機課綱搜尋，或稍後重試。"
GROUNDING_FALLBACK = "這次顧問回覆未通過資料核對，未顯示模型內容。可稍後重試，或先查看可核對的公開課綱。"


HAS_COURSE = {"已回報通過": "依你的紀錄，「{}」你已經修過了。", "正在修習": "依你的紀錄，「{}」你這學期正在修。"}


def _by_grading(message: str, history: list[dict], taken: set[str]) -> tuple[str, list[dict]] | None:
    """Courses without exams or homework, read from the saved grading when the model gave none."""
    electives = past_elective_candidates()
    current = grading_candidates(message)
    titles = [course["title"] for course in (*current, *electives)]
    wanted = [(label, english, check) for label, english, check, asked in (
        ("考試", "exam", exam_free, avoids_exams(message, titles)),
        ("固定作業", "regular homework", homework_free, avoids_homework(message, titles))) if asked]
    if not wanted:
        return None
    courses = [course for course in (*current, *electives) if course["course_id"] not in taken
               and course["title"] not in NOT_CHOSEN and all(check(course["title"]) for _, _, check in wanted)]
    said = " ".join([message, *(row["text"] for row in history if row["role"] == "user")])
    if re.search(r"下學期|下個學期|next (?:semester|term)", said, re.IGNORECASE):
        half = term_status().split("下學期是 ")[1][:5][-1]
        courses.sort(key=lambda course: not any(term.endswith(half) for term in re.findall(
            r"\d{3}-[12]", usual_semester(course["title"]))))
    courses = courses[:3]
    if not courses:
        return None
    # The item list is enough here; a syllabus note can run to a page.
    lines = []
    for course in courses:
        grading = grading_text(course["title"]).replace("：補充說明：", "：").partition("；補充說明")[0].rstrip("。")
        lines.append(f"「{course['title']}」{grading}；{usual_semester(course['title'])}。")
    head = ("These courses list no " + " or ".join(row[1] for row in wanted) + " in their syllabus grading:"
            if in_english(message) else
            f"課綱的成績評量裡沒有列{'和'.join(row[0] for row in wanted)}的課，可以先看這幾門；之後開不開以學校公告為準：")
    return "\n".join([head, *lines]), courses


def _asks_about(message: str, suggestion: dict) -> bool:
    if not suggestion or avoids_exams(message) or avoids_homework(message):
        return False  # A new condition is a new request: the old suggestion may not meet it.
    text = full_course_names(message)
    titles = [course["title"] for course in suggestion["courses"]]
    if any(title in text for title in titles):
        return bool(ASKS_WHY.search(message)) or any(re.search(rf"為(?:什麼|何|啥)(?:會)?是「?{re.escape(title)}", text) for title in titles)
    return bool(ASKS_WHY.search(message)) and not any(title in text for title in course_titles())


def _why_suggested(suggested: dict, english: bool) -> str:
    """The reasons already checked against the syllabus, for when a new explanation does not pass."""
    request = suggested["request"].strip().rstrip("。．.？?！!")
    request = request if len(request) <= 60 else request[:60] + "…"
    lines = [(f"You asked: “{request}”. This is what the syllabus shows:" if english
              else f"你那時說「{request}」，我是照課綱這幾點挑的：")]
    for course in suggested["courses"][:3]:
        reason = (course.get("explanation") or {}).get("reason") or grading_text(course["title"])
        lines.append(f"「{course['title']}」{reason.rstrip('。')}。")
    return "\n".join(lines)


def term_status() -> str:
    """「本學期是 115-1，下學期是 115-2」, from the syllabi collected for this term."""
    current = current_term()
    year, half = current.split("-")
    following = f"{year}-2" if half == "1" else f"{int(year) + 1}-1"
    return f"本學期是 {current}，已經開始上課；下學期是 {following}，課表以學校公告為準。"


def _safe_error_metadata(error: Exception) -> dict:
    name = type(error).__name__
    code = getattr(error, "code", None)
    return {"error_type": name if name in {"ClientError", "ServerError", "TimeoutError",
                                           "ConnectionError", "RuntimeError", "OSError"}
            else "provider_error",
            "provider_error_code": code if type(code) is int and 400 <= code <= 599 else None}


class AdvisorChat:
    def __init__(self, *, client_factory=None, memory_reader=read_interest,
                 matcher=interest_matches, clock=monotonic, records_reader=None):
        self.client_factory = client_factory
        # (title, credits) -> 已回報通過 / 正在修習 / 修課狀態待確認; only candidates' statuses go to Gemini.
        self.records_reader = records_reader or (lambda: {})
        self.memory_reader = memory_reader
        self.matcher = matcher
        self.clock = clock
        self._sessions: dict[str, dict] = {}
        self._lock = Lock()

    def note(self, message: str, answer: str, session_id: str | None = None) -> str | None:
        """Record a turn the host answered itself; returns the session the advisor continues from."""
        rows = [{"role": "user", "text": safety_audit.redacted("advisor", message.strip())},
                {"role": "model", "text": answer.strip()}]
        with self._lock:
            now = self.clock()
            session = self._sessions.get(session_id or "")
            if session is None or session["deadline"] <= now:
                try:
                    session_id = self._open(now)
                except ValueError:
                    return session_id  # Every conversation is busy: the reply matters more than the note.
                session = self._sessions[session_id]
            if not session["busy"]:
                session["history"] = (session["history"] + rows)[-HISTORY_ENTRIES:]
                session["deadline"] = now + SESSION_TTL_SECONDS
            return session_id

    def explains(self, message: str, session_id: str | None) -> bool:
        """Whether the message asks why this conversation's last suggestion was made."""
        with self._lock:
            session = self._sessions.get(session_id or "")
            suggestion = session["suggested"] if session and session["deadline"] > self.clock() else {}
        return _asks_about(message, suggestion)

    def _open(self, now: float) -> str:
        """A new empty session; the caller holds the lock."""
        if len(self._sessions) >= MAX_SESSIONS:
            idle = [key for key, value in self._sessions.items() if not value["busy"]]
            if not idle:
                raise ValueError("目前對話數已滿，請稍後重試。")
            del self._sessions[min(idle, key=lambda key: self._sessions[key]["deadline"])]
        session_id = uuid4().hex
        self._sessions[session_id] = {"history": [], "matches": [], "suggested": {},
                                      "deadline": now + SESSION_TTL_SECONDS, "busy": False}
        return session_id

    def reply(self, message: str, session_id: str | None = None, *, gemini_enabled: bool = True,
              brief: CourseBrief | None = None) -> dict:
        if type(message) is not str or not 0 < len(message.strip()) <= 2000:
            raise ValueError("請提供 1–2000 字的探索訊息。")
        if session_id is not None and (type(session_id) is not str or
                                       re.fullmatch(r"[0-9a-f]{32}", session_id) is None):
            raise ValueError("對話識別碼無效；請開始新對話。")
        # History keeps the redacted text, so later turns cannot resend the original identifiers.
        message = safety_audit.redacted("advisor", message.strip())
        with self._lock:
            now = self.clock()
            self._sessions = {key: value for key, value in self._sessions.items()
                              if value["deadline"] > now or value["busy"]}
            if session_id is None:
                session_id = self._open(now)
            session = self._sessions.get(session_id)
            if session is None:
                raise ValueError("對話已過期；請開始新對話。")
            if session["busy"]:
                raise ValueError("上一輪仍在處理，請稍後重試。")
            session["busy"] = True
            history = list(session["history"])
            previous_matches = list(session["matches"])
            suggested = dict(session["suggested"]) if _asks_about(message, session["suggested"]) else {}

        try:
            saved = self.memory_reader()
            interests = [item["value"] for item in saved.get("interests", [])]
            if not interests and saved.get("interest"):
                interests = [saved["interest"]]
            interests = [safety_audit.redacted("advisor", interest) for interest in interests]
            correction = bool(CORRECTION.search(message))
            refused_text = message if correction else ""
            positive = re.search(r"(?:想改看|改看|想看|想學|改學|改成|想找)([^，。；;]+)", message) if correction else None
            query = positive.group(1).strip() if positive else message
            if interests and COURSE_REQUEST.search(message) and not CORRECTION.search(message):
                query += "\n已確認興趣（僅供參考，當次需求優先）：" + "、".join(interests)
            lexical: dict[str, Any] = self.matcher(query, "offline")
            if correction:
                if positive:
                    negative = refused_text = message[:positive.start()]
                    lexical = {**lexical, "matches": [course for course in lexical["matches"]
                               if not any(token in negative and token not in query
                                          for token in (course["title"][i:i + 2]
                                                        for i in range(len(course["title"]) - 1)))]}
                else:
                    lexical = {**lexical, "matches": []}
            if previous_matches and not CORRECTION.search(message) and (
                    not lexical["matches"] or FOLLOW_UP.search(message)):
                lexical = {**lexical, "matches": previous_matches,
                           "notice": "沿用這輪對話先前查到的公開課綱候選；請核對是否仍符合目前想法。"}
            if suggested:
                # Why these: the reply needs the courses it suggested, not a new search.
                lexical = {**lexical, "matches": [course for course in suggested["courses"] if course.get("evidence")]}
            elif avoids_exams(message, [course["title"] for course in lexical["matches"]]):
                # Courses carried over from the last turn pass the same check as new ones.
                lexical = {**lexical, "matches": [course for course in lexical["matches"] if exam_free(course["title"])]}
            lexical = {**lexical, "ranking_status": "fallback_lexical"}
            guidance = advisor_prompt.guidance(message)
            digest = hashlib.sha256(guidance.encode("utf-8")).hexdigest()
            fallback_matches = ({**lexical, "matches": [],
                                 "notice": "未沿用被否定方向，請明確提供新方向或重試。"}
                                if correction else lexical)
            # Naming a course ("圖學") asks about courses even without the word 課程.
            names_course = any(course["title"][i:i + 2] in message for course in lexical["matches"]
                               for i in range(len(course["title"]) - 1))
            asks_courses = bool(COURSE_REQUEST.search(message)) or names_course
            result: dict[str, Any] = {"interest_count": len(interests), "status": "offline_fallback", "intent": "courses" if asks_courses
                      else "explore", "session_id": session_id,
                      "answer": FALLBACK,
                      "matches": fallback_matches if asks_courses
                      else {**fallback_matches, "matches": []},
                      "skill_version": SKILL_VERSION, "instruction_sha256": digest,
                      "fallback_reason": "model_error"}
            client = None
            model_requests = 0
            responses: list[Any] = []
            taken: set[str] = set()

            def grounded_answer() -> dict:
                """A request for courses without exams or homework gets the syllabus facts, whatever the draft did."""
                if suggested:
                    kept = [course for course in suggested["courses"] if course["course_id"] not in taken]
                    return {"answer": _why_suggested({**suggested, "courses": kept}, in_english(message)), "intent": "courses",
                            "grounded": True, "matches": {**lexical, "matches": kept}} if kept else {}
                found = None if correction or not wants_courses(message) else _by_grading(message, history, taken)
                return {"answer": found[0], "intent": "courses", "grounded": True,
                        "matches": {**lexical, "matches": found[1]}} if found else {}

            def remember(answer: str, courses: list[dict]) -> None:
                with self._lock:
                    session["history"] = (history + [{"role": "user", "text": message},
                                                    {"role": "model", "text": answer.strip()}])[-HISTORY_ENTRIES:]
                    session["matches"] = lexical["matches"]
                    if courses and not suggested:
                        session["suggested"] = {"request": message, "courses": courses}

            def without_draft() -> dict:
                """The syllabus answer in place of a refused draft; it is part of the conversation too."""
                listed = grounded_answer()
                if listed:
                    remember(listed["answer"], listed["matches"]["matches"])
                return listed

            try:
                if is_crisis(message):
                    return {**result, "intent": "explore", "answer": CRISIS_REPLY, "fallback_reason": "crisis",
                            "matches": {**fallback_matches, "matches": []}}
                if not gemini_gateway.gate(gemini_enabled, "advisor", message):
                    return {**result, "fallback_reason": "gemini_disabled"}
                if self.client_factory is not None:
                    client = self.client_factory()
                else:
                    project, location, _ = gemini_gateway.settings()
                    if not project:
                        return {**result, "fallback_reason": "configuration"}
                    client = gemini_gateway.open_client(project, location, timeout_ms=ADVISOR_TIMEOUT_MS)
                from google.genai import types

                # The student agreed to share course status: Gemini then speaks to it directly,
                # and may not offer a course already taken or being taken.
                reasons = self.records_reader()
                wanted = NOT_NOW.sub("", message)
                workload = bool(grading_candidates(message)) and wants_courses(message)
                needed = (brief is None or brief.needed or bool(brief.titles) or bool(suggested) or workload
                          or bool(COURSE_REQUEST.search(wanted)) or wants_courses(wanted))
                said = "\n".join(row["text"] for row in history[-4:])
                file = course_dossier.prepare(
                    message, query=query, lexical=lexical["matches"], refused_text=refused_text, workload=workload,
                    brief=brief._replace(needed=needed) if brief else CourseBrief(),
                    earlier=named_courses(said) if needed and not correction else (),
                    recorded=reasons)
                if suggested:
                    file = file.only([course["course_id"] for course in suggested["courses"]])
                evidence = file.evidence()
                statuses = {key: reasons[course["title"], course["credits"]] for key, course in file.courses.items()
                            if (course["title"], course["credits"]) in reasons}
                taken.update(statuses)

                shared: set[str] = set()  # Courses whose status Gemini was actually told.

                def rows(course_ids: list[str]) -> list[dict]:
                    """What Gemini reads about these courses; a taken course says so."""
                    shared.update(key for key in course_ids if key in statuses)
                    return [file.row(key) | ({"student_status": statuses[key]} if key in statuses else {})
                            for key in course_ids]

                public = rows(file.detailed)
                context = {"approved_interests": interests, "public_candidates": public,
                           **({"course_index": file.index} if file.index else {}), "term_status": term_status(),
                           "memory_status": "read_only; memory changes are proposed by a separate host step that the student approves or rejects"}
                if suggested:
                    context["last_suggestion"] = {"student_request": suggested["request"],
                                                  "titles": [course["title"] for course in suggested["courses"]]}
                system = advisor_prompt.system_instruction(guidance, context, message,
                                                           needed=needed, explains=bool(suggested))
                contents = [types.Content(role=row["role"], parts=[types.Part.from_text(text=row["text"])])
                            for row in history]
                contents.append(types.Content(role="user", parts=[types.Part.from_text(text=message)]))
                model = gemini_gateway.settings().model
                available = {key: course for key, course in file.courses.items()
                             if needed and key not in taken and key not in file.refused}

                def draft(repair: bool) -> Draft:
                    nonlocal model_requests
                    model_requests += 1
                    response = client.models.generate_content(
                        model=model, contents=contents,
                        config=types.GenerateContentConfig(
                            system_instruction=system + (advisor_prompt.REPAIR if repair else ""),
                            response_mime_type="application/json", response_json_schema=advisor_prompt.DRAFT_SCHEMA,
                            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True)))
                    responses.append(response)
                    return read_draft(response, message, needed=needed, available=available, taken=taken,
                                      detailed=file.detailed, evidence=evidence)

                for attempt in range(2):
                    try:
                        intent, answer, ids, notes, goal, action = draft(repair=bool(attempt))
                    except (ValueError, TypeError, KeyError):
                        if attempt:
                            raise
                        continue  # One malformed draft gets the same single repair as an unsupported one.
                    model_requests += 1
                    # The reviewer reads the full facts of the courses this reply names, and the index for the rest.
                    named = named_courses("\n".join([answer, goal, action, *(note["fact"] for note in notes)]))
                    checked = [key for key in dict.fromkeys([*ids, *named]) if key in file.courses]
                    try:
                        verify_reply(client, model, answer, notes, history, message, interests, rows(checked), goal,
                                      action, responses=responses, index=file.index)
                        break
                    except SupportError as failure:
                        if attempt or failure.code == "format_invalid":
                            raise
                # Naming a course the student already has reads as a new suggestion unless the reply says so.
                for key in named_courses(answer):
                    status = statuses.get(key)
                    if status in HAS_COURSE and "修過" not in answer and "正在修" not in answer:
                        answer = f"{answer.strip()}\n{HAS_COURSE[status].format(file.courses[key]['title'])}"
                        break
                if not ids and not suggested and (listed := grounded_answer()):
                    # The draft only asked back; the question was which courses fit.
                    answer = listed["answer"]
                    intent, notes = "courses", []
                    ids = [course["course_id"] for course in listed["matches"]["matches"]]
                    available |= {course["course_id"]: course for course in listed["matches"]["matches"]}
                by_note = {note["course_id"]: note for note in notes}
                ranked = []
                for course_id in ids:
                    item = {**available[course_id]}
                    note = by_note.get(course_id)
                    if note:
                        locator = next(evidence_row["locator"] for row in public
                                       if row["course_id"] == course_id
                                       for evidence_row in row["evidence"]
                                       if evidence_row["id"] == note["evidence_id"])
                        item["explanation"] = {"reason": note["fact"], "evidence_locator": locator}
                    ranked.append(item)
                result = {**result, "status": "answered", "intent": intent, "records_shared": bool(shared),
                          "answer": answer.strip(), "goal": goal, "action": action,
                          "matches": {**lexical, "mode": "gemini_enterprise",
                                      "model_requests": model_requests,
                                      "usage": gemini_gateway.token_usage(responses),
                                      "ranking_status": "advisor_selected", "matches": ranked,
                                      "method": "Advisor Skill chose from local public syllabus candidates",
                                      "notice": (lexical["notice"] + " " if previous_matches and
                                                 lexical["notice"].startswith("沿用") else "")
                                      + "顧問只從公開課綱候選中選課；課程事實由公開證據核對。"}}
                result.pop("fallback_reason")
                remember(answer, ranked)
                return result
            except SupportError:
                safety_audit.record("advisor", "blocked", "unsupported_course_fact", message)
                result = {**result, "answer": GROUNDING_FALLBACK, **without_draft()}
                return {**result, "fallback_reason": "unsupported_course_fact",
                        "matches": {**result["matches"], "model_requests": model_requests,
                                    "usage": gemini_gateway.token_usage(responses)}}
            except (ValueError, TypeError, KeyError):
                safety_audit.record("advisor", "blocked", "invalid_response", message)
                result = {**result, **without_draft()}
                return {**result, "fallback_reason": "invalid_response",
                        "matches": {**result["matches"], "model_requests": model_requests,
                                    "usage": gemini_gateway.token_usage(responses)}}
            except Exception as error:
                if gemini_gateway.out_of_credit(error):
                    result = {**result, "answer": gemini_gateway.NO_CREDIT}
                return {**result, **_safe_error_metadata(error),
                        "matches": {**result["matches"], "model_requests": model_requests,
                                    "usage": gemini_gateway.token_usage(responses)}}
            finally:
                if client is not None:
                    try:
                        client.close()
                    except Exception:
                        pass
        finally:
            with self._lock:
                session["busy"] = False
                session["deadline"] = self.clock() + SESSION_TTL_SECONDS
