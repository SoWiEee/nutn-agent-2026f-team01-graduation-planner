"""Local same-origin API and production static entrypoint for the Vue app."""

from __future__ import annotations

import re
import json
from uuid import uuid4
from contextlib import asynccontextmanager
from importlib import import_module
from ipaddress import ip_address
import mimetypes
from pathlib import Path
from time import perf_counter
from threading import Thread
from typing import Any
from urllib.parse import urlsplit

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from starlette.concurrency import run_in_threadpool
from starlette.middleware.gzip import GZipMiddleware

from .generation import GenerationError, generate, rewrite_question
from .agent_memory import MemoryAgent
from .advisor_chat import AdvisorChat
from .chat_replies import CRISIS_REPLY, is_crisis
from .central_agent import coordinate as coordinate_agents, record_refusal
from .agent_collaboration import plan_edit, discuss_task
from .agent_routing import route_request, without_course_names
from .past_corpus import with_current, with_past
from .past_offerings import past_courses
from .mcp import McpServer
from .orchestration import execute
from .course_comparison import compare_courses
from .course_recommendation import interest_matches
from .planning_workflow import planning_workflow
from .plan_store import PlanConflict, PlanNotFound, PlanStore
from .benchmark_report import BenchmarkUnavailable, load_gemini_report, load_report, load_safety_report
from .study_tasks import StudyTaskStore, TaskConflict, TaskNotFound
from .plan_comparison import compare_stored_plans, comparison_ids
from .semester_planner import build_semester_plan_from_request, record_reasons, taken_reason
from .service import run_query
from .student_records import sources_payload, student_records_payload
from . import istu_import, record_manager, preferences
from .graduation_gaps import gaps_payload, graduation_answer
from .tool_use import ToolError, load_tool_host
from . import gemini_gateway, safety_audit
from . import plan_save_agent


ROOT = Path(__file__).resolve().parents[1]
FRONTEND_DIST = ROOT / "frontend" / "dist"
SPA_ROUTES = {"/", "/overview", "/graduation", "/plan", "/courses", "/advisor", "/sources"}
ASPECT_LABELS = {
    "course_approach": "教學方式與目標",
    "course_topics": "課程主題",
    "final_outcome": "期末成果",
    "project_format": "專題指定形式",
    "assessment": "評量方式",
    "course_identity": "課程身分與學分",
    "prerequisites": "先備知識",
    "weekly_sequence": "每週學習順序",
}
memory_agent = MemoryAgent()
def _record_reasons() -> dict:
    return record_reasons(student_records_payload())


advisor_chat = AdvisorChat(records_reader=_record_reasons)


def load_data() -> tuple[dict, dict, dict]:
    return tuple(
        json.loads((ROOT / path).read_text(encoding="utf-8"))
        for path in ("data/corpus.json", "data/source_registry.json", "eval/fixed_queries.json")
    )


def tool_use_result(tool: str, arguments: object, *, confirmed: bool = False,
                    confirmation_digest: str | None = None) -> dict:
    """Run one host-mediated tool call and keep the evidence chain in the response."""
    try:
        result = load_tool_host().call(tool, arguments, confirmed=confirmed,
                                       confirmation_digest=confirmation_digest)
    except ToolError as exc:
        return {
            "status": "tool_failed",
            "tool": tool,
            "trace": {
                "model_proposal": {"name": tool, "arguments": arguments},
                "host_validation": "stopped",
                "tool_result": None,
                "function_response": {"error": exc.as_dict()},
                "stop_code": exc.code,
                "retryable": exc.retryable,
                "result_unknown": exc.result_unknown,
                "retries": 0,
                "max_retries": 0,
            },
            "error": exc.as_dict(),
        }
    return {
        "status": "tool_executed",
        "tool": tool,
        "trace": {
            "model_proposal": {"name": tool, "arguments": arguments},
            "host_validation": "passed",
            "tool_result": result,
            "function_response": {"result": result},
            "stop_code": None,
            "retryable": False,
            "result_unknown": False,
            "retries": 0,
            "max_retries": 0,
        },
        "result": result,
    }


def _corpus_from_read_tool(corpus: dict, registry: dict, result: dict) -> tuple[dict, dict]:
    """Use the read tool's returned course/source facts as the RAG input."""
    course = result["course"]
    tool_source = result["source"]
    canonical_chunks = {chunk["chunk_id"]: chunk for chunk in corpus["chunks"]}
    chunks = [
        {
            **canonical_chunks.get(chunk["chunk_id"], {}),
            **chunk,
            "source_id": tool_source["source_id"],
            "source_version": tool_source["source_version"],
        }
        for chunk in course["chunks"]
    ]
    source_cards = [
        {
            **source,
            "original_url": tool_source["url"],
            "status": tool_source["status"],
        }
        for source in registry["sources"]
        if source["source_id"] == tool_source["source_id"]
    ]
    return (
        {**corpus, "index_version": course["index_version"], "chunks": chunks},
        {"sources": source_cards},
    )


def classify_question(question: str, fixtures: dict) -> dict | None:
    """Small, explicit intent router; not a general-purpose question classifier."""
    for case in fixtures["queries"]:
        if question.strip() == case["query"]:
            return case
    q = without_course_names(question).casefold()
    if any(term in q for term in ("畢業", "已修", "還差", "未來開課", "下學期", "授課老師", "教授")):
        return None
    if any(term in q for term in ("unity", "3d 遊戲", "指定作品", "一定要做")):
        aspects = ["project_format"]
    else:
        aspects = []
        for aspect, terms in (
            ("course_approach", ("opengl", "怎麼學", "教學", "目標", "怎麼用")),
            ("course_topics", ("學什麼", "學到", "教什麼", "上什麼", "在幹嘛", "在做什麼", "內容", "主題", "技術", "知識", "單元", "會碰到", "教 java", "教java")),
            ("final_outcome", ("成果", "做出", "專題", "實作專案", "培養能力")),
            ("assessment", ("評分", "成績", "評量", "比例", "小考", "期中考", "期末考", "各占", "各佔")),
            ("course_identity", ("學分", "必修", "選修")),
            ("prerequisites", ("先備", "先修", "前置", "基礎")),
            ("weekly_sequence", ("每週", "進度", "順序")),
        ):
            if any(term in q for term in terms):
                aspects.append(aspect)
        if "期末" in q and "期末考" not in q and "final_outcome" not in aspects:
            aspects.append("final_outcome")
    if not aspects:
        return None
    return {"case_id": "web-custom", "query": question, "required_aspects": aspects}


def answer_question(question: str, mode: str = "offline", course_id: str = "computer-graphics", executor: str = "langgraph") -> dict:
    if not isinstance(question, str) or not question.strip() or len(question) > 500:
        raise ValueError("問題需為 1–500 個字元。")
    if mode not in ("offline", "gemini_enterprise"):
        raise ValueError("不支援的回答模式。")
    if executor not in ("manual", "langgraph"):
        raise ValueError("不支援的執行器。")
    if not isinstance(course_id, str) or not course_id:
        raise ValueError("course_id 必須是非空文字。")
    if is_crisis(question):
        return {"status": "unsupported", "reason": CRISIS_REPLY, "answer": None,
                "retrieval": None, "generation": None, "tool_use": None}
    if mode == "gemini_enterprise":
        question = safety_audit.redacted("course_qa", question)

    def stopped(status, reason, state, generation=None):
        rewrite_requests = state.get("rewrite_requests", 0)
        if generation is not None or rewrite_requests:
            generation = {**(generation or {}), "model_requests": (generation or {}).get("model_requests", int(bool((generation or {}).get("llm_actually_called")))) + rewrite_requests,
                          "llm_actually_called": bool(rewrite_requests or (generation or {}).get("llm_actually_called"))}
        return {"response": {
            "status": status, "reason": reason, "answer": None,
            "retrieval": state.get("retrieval"), "generation": generation,
            "tool_use": state.get("read_tool"),
        }}

    def prepare(state):
        corpus, registry, fixtures = load_data()
        if course_id.startswith("past:"):
            corpus, registry = with_past(corpus, registry)
        else:
            corpus = with_current(corpus, registry)
        case = classify_question(question.strip(), fixtures)
        rewrite_requests = 0
        rewrite = None
        if case is None and mode == "gemini_enterprise":
            source_ids = {source["source_id"] for source in registry["sources"]
                          if source.get("course_id") == course_id and source.get("status") == "active_for_fixture"}
            public_texts = [chunk["text"] for chunk in corpus["chunks"] if chunk["source_id"] in source_ids]
            if public_texts:
                rewrite = rewrite_question(question.strip(), public_texts)
                rewrite_requests = (rewrite or {}).get("model_requests", int(bool(rewrite)))
                if rewrite and rewrite.get("out_of_credit"):
                    return stopped("generation_failed", gemini_gateway.NO_CREDIT,
                                   {**state, "rewrite_requests": rewrite_requests},
                                   {"mode": mode, "llm_actually_called": True, "model_requests": 0, "retries": 0,
                                    "diagnostics": {"stage": "generation", "category": "out_of_credit",
                                                    "error_type": "ClientError", "provider_code": 402}})
                if rewrite and rewrite.get("aspects"):
                    case = {"case_id": "web-semantic", "query": question.strip() + " " + " ".join(rewrite["phrases"]),
                            "required_aspects": rewrite["aspects"]}
        if case is None:
            return stopped(
                "unsupported",
                "目前只支援已收錄課程的內容、期末成果、評量、學分與先備知識等問題；無法從問題判定需要查哪個面向。",
                {**state, "rewrite_requests": rewrite_requests},
            )
        return {"case": case, "corpus": corpus, "registry": registry, "fixtures": fixtures,
                "rewrite_requests": rewrite_requests, "semantic_rewrite": rewrite}

    def read(state):
        read_tool = tool_use_result("read_course_data", {"course_id": course_id})
        if read_tool["status"] != "tool_executed":
            return stopped("tool_failed", "讀取課程資料工具失敗，系統已停止 RAG 檢索。",
                           {"read_tool": read_tool}, {"mode": mode, "llm_actually_called": False})
        corpus, registry = _corpus_from_read_tool(state["corpus"], state["registry"], read_tool["result"])
        return {"read_tool": read_tool, "corpus": corpus, "registry": registry}

    def retrieve(state):
        result = run_query(state["case"], state["corpus"], state["registry"], top_k=state["fixtures"]["top_k"])
        result["query"] = question.strip()
        retrieval = _retrieval_details(state, result)
        if state.get("semantic_rewrite"):
            retrieval["semantic_rewrite"] = state["semantic_rewrite"]
        return {"result": result, "retrieval": retrieval}

    def gate(state):
        if not state["result"]["can_answer"]:
            return stopped("insufficient_evidence", "課綱片段沒有涵蓋這個問題需要的內容，因此沒有產生回答；這不代表課綱一定沒有這項資訊。",
                           state, {"mode": mode, "llm_actually_called": False})
        return {}

    def summarize(state):
        try:
            generated = generate(state["result"], state["corpus"], mode=mode)
        except RuntimeError as exc:
            return stopped("generation_failed", str(exc), state,
                           {"mode": mode, "llm_actually_called": getattr(exc, "request_sent", False),
                            "model_requests": getattr(exc, "model_requests", int(getattr(exc, "request_sent", False))),
                            "retries": getattr(exc, "retries", 0), "diagnostics": getattr(exc, "diagnostics", None)})
        generated["model_requests"] = generated.get("model_requests", int(bool(generated.get("llm_actually_called")))) + state.get("rewrite_requests", 0)
        generated["llm_actually_called"] = bool(generated.get("llm_actually_called") or state.get("rewrite_requests"))
        return {"response": {
            "status": "answered",
            "reason": "必要面向都有檢索證據。" + ("已完成 Gemini 生成與事實覆蓋檢查。" if mode == "gemini_enterprise" else "目前顯示原始證據摘要，未呼叫 LLM。"),
            "answer": generated["answer"], "retrieval": state["retrieval"], "tool_use": state["read_tool"],
            "generation": {key: generated.get(key) for key in (
                "mode", "provider", "model", "llm_actually_called", "usage", "provider_call_state",
                "fact_coverage", "citation_validation", "answer_completion", "unsupported_numeric_claims", "semantic_verification", "model_requests", "retries", "diagnostics",
            )},
        }}

    return execute({"prepare": prepare, "read_course": read, "retrieve": retrieve,
                    "evidence_gate": gate, "generate": summarize}, executor)


def _retrieval_details(state: dict, result: dict) -> dict:
    corpus, case, fixtures = state["corpus"], state["case"], state["fixtures"]
    chunk_by_id = {chunk["chunk_id"]: chunk for chunk in corpus["chunks"]}
    candidates: list[dict[str, Any]] = [
        {
            **row,
            "locator": chunk_by_id[row["chunk_id"]]["locator"],
            "text": chunk_by_id[row["chunk_id"]]["text"],
            "supported_aspects": chunk_by_id[row["chunk_id"]]["supported_aspects"],
            "selected": row["chunk_id"] in result["selected_context"],
        }
        for row in result["candidate_chunks"]
    ]
    evidence = {
        aspect: [row["chunk_id"] for row in candidates if aspect in row["supported_aspects"]]
        for aspect in case["required_aspects"]
    }
    return {
        "algorithm": "BM25 + sparse TF-IDF cosine → RRF (k=60)",
        "top_k": result["trace"]["attempts"][-1]["top_k"], "index_version": result["index_version"],
        "attempts": result["trace"]["attempts"], "stop_reason": result["trace"]["stop_reason"],
        "latency_ms": result["latency_ms"], "required_aspects": case["required_aspects"],
        "aspect_evidence": evidence, "covered": sum(bool(ids) for ids in evidence.values()),
        "total": len(evidence), "missing_aspects": result["missing_aspects"],
        "candidates": candidates, "selected_context": result["selected_context"], "citations": result["citations"],
    }




@asynccontextmanager
async def lifespan(_app):
    # Importing LangGraph takes about two seconds; load it now so the first question does not wait.
    Thread(target=import_module, args=("langgraph.graph",), daemon=True).start()
    try:
        yield
    finally:
        await run_in_threadpool(istu_import.manager.shutdown)


app = FastAPI(title="NUTN 課程理解與畢業規劃 Agent", docs_url=None, redoc_url=None, openapi_url=None,
              lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=5)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    path = request.url.path
    try:
        if path in {"/api", "/mcp"} or path.startswith(("/api/", "/mcp/")):
            _private_plan_request(request, allow_empty_site=True)
    except HTTPException as exc:
        response = JSONResponse(status_code=exc.status_code, content={"error": exc.detail})
    else:
        if path.startswith("/api/") and request.headers.get("X-Dev-Trace") == "1":
            run_id = str(uuid4())
            events: list[dict] = []
            token = safety_audit.current_trace.set((run_id, events))
            try:
                response = await call_next(request)
                response.headers["X-Run-Id"] = run_id
                response.headers["X-Safety-Decisions"] = json.dumps(events, separators=(",", ":"))
                response.headers["Cache-Control"] = "no-store"
            finally:
                safety_audit.current_trace.reset(token)
        else:
            response = await call_next(request)
    response.headers.setdefault("Cache-Control", "no-store")
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
        "connect-src 'self'; base-uri 'none'; form-action 'self'"
    )
    return response


@app.exception_handler(HTTPException)
async def http_error_response(request: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"error": exc.detail})


@app.exception_handler(PlanNotFound)
@app.exception_handler(TaskNotFound)
async def not_found_response(request: Request, exc: Exception):
    return JSONResponse(status_code=404, content={"error": str(exc)})


@app.exception_handler(PlanConflict)
@app.exception_handler(TaskConflict)
async def conflict_response(request: Request, exc: Exception):
    return JSONResponse(status_code=409, content={"error": str(exc)})


@app.exception_handler(ValueError)
async def invalid_input_response(request: Request, exc: ValueError):
    return JSONResponse(status_code=400, content={"error": str(exc)})


@app.exception_handler(GenerationError)
async def generation_error_response(request: Request, exc: GenerationError):
    return JSONResponse(status_code=502, content={"error": str(exc)})


@app.exception_handler(Exception)
async def unexpected_error_response(request: Request, exc: Exception):
    return JSONResponse(status_code=500, content={"error": "服務暫時無法處理問題，請稍後再試。"})


def _valid_local_host(host: str) -> bool:
    try:
        parsed = urlsplit(f"http://{host}")
        return (
            parsed.hostname in {"127.0.0.1", "localhost", "::1"}
            and parsed.port is not None
            and not parsed.username and not parsed.password
            and not parsed.path and not parsed.query and not parsed.fragment
        )
    except ValueError:
        return False


def _local_same_origin_request(request: Request, *, allow_empty_site: bool = False) -> bool:
    host = request.headers.get("host", "")
    origin = request.headers.get("origin")
    site = request.headers.get("sec-fetch-site", "")
    allowed_sites = {"none", "same-origin"} | ({""} if allow_empty_site else set())
    return (
        _valid_local_host(host)
        and site in allowed_sites
        and (not origin or origin == f"http://{host}")
    )


def _private_plan_request(request: Request, *, allow_empty_site: bool = False) -> None:
    try:
        local_peer = request.client is not None and ip_address(request.client.host).is_loopback
    except ValueError:
        local_peer = False
    if not local_peer or not _local_same_origin_request(request, allow_empty_site=allow_empty_site):
        raise HTTPException(status_code=403, detail="只接受本機同源請求。")


async def _read_plan_json(request: Request, limit: int = 32768) -> dict:
    _validate_post_origin(request)
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > limit:
            raise ValueError("請求資料超過允許大小。")

    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("計畫資料包含重複欄位。")
            result[key] = value
        return result

    def invalid_number(_value):
        raise ValueError("計畫資料不可包含無效數字。")

    try:
        result = json.loads(body.decode("utf-8"), object_pairs_hook=pairs, parse_constant=invalid_number)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
        raise ValueError("請提供有效的 JSON 資料。") from None
    if not isinstance(result, dict):
        raise ValueError("計畫資料必須是物件。")
    return result


def _validate_post_origin(request: Request) -> str:
    host = request.headers.get("host", "")
    origin = request.headers.get("origin")
    if origin and origin not in (f"http://{host}", f"https://{host}"):
        raise HTTPException(status_code=403, detail="只接受同源頁面的請求。")
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        raise HTTPException(status_code=415, detail="請使用 application/json。")
    return host


async def _read_json(request: Request):
    try:
        content_length = int(request.headers.get("content-length", "0"))
    except ValueError as exc:
        raise ValueError("請送出小於 4 KB 的 JSON 問題。") from exc
    if not 0 < content_length <= 4096:
        raise ValueError("請送出小於 4 KB 的 JSON 問題。")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 4096:
            raise ValueError("請送出小於 4 KB 的 JSON 問題。")
    return json.loads(body.decode("utf-8"))


def _gemini_consent(data: dict, audit_surface: str | None = None) -> bool:
    """Gemini runs only on an explicit per-request opt-in; anything else stays local."""
    if "gemini_enabled" in data and type(data["gemini_enabled"]) is not bool:
        raise ValueError("gemini_enabled 必須是布林值。")
    enabled = data.get("gemini_enabled", False)
    if audit_surface:
        return gemini_gateway.gate(enabled, audit_surface,
                                   data.get("message") or data.get("question") or data.get("query") or "")
    return enabled


def _json(status: int, payload: dict) -> JSONResponse:
    return JSONResponse(status_code=status, content=payload)


def _serve_frontend(request: Request) -> Response:
    if not FRONTEND_DIST.is_dir():
        return _json(503, {"error": "前端尚未建置，請在 frontend 執行 vp build。"})
    path = request.url.path
    relative = "index.html" if path in SPA_ROUTES else path.lstrip("/")
    root = FRONTEND_DIST.resolve()
    candidate = (root / relative).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        return _json(404, {"error": "找不到頁面。"})
    if not candidate.is_file():
        return _json(404, {"error": "找不到頁面。"})
    media_type = (
        {".woff": "font/woff", ".woff2": "font/woff2"}.get(candidate.suffix.lower())
        or mimetypes.guess_type(candidate.name)[0]
        or "application/octet-stream"
    )
    if path.startswith("/assets/"):
        cache_control = "public, max-age=31536000, immutable"
    elif path.startswith("/fonts/"):
        cache_control = "public, max-age=86400, must-revalidate"
    elif candidate.name == "index.html":
        cache_control = "no-cache"
    else:
        cache_control = "no-store"
    response = FileResponse(candidate, media_type=media_type, stat_result=candidate.stat(),
                            headers={"Cache-Control": cache_control})
    if path.startswith("/fonts/") and request.headers.get("if-none-match") == response.headers["ETag"]:
        return Response(status_code=304, headers={
            "Cache-Control": cache_control,
            "ETag": response.headers["ETag"],
            "Last-Modified": response.headers["Last-Modified"],
        })
    return response


@app.get("/api/student-records")
async def get_student_records(request: Request):
    _private_plan_request(request)
    return await run_in_threadpool(student_records_payload)


@app.get("/api/dev/student-benchmark")
async def get_student_benchmark(request: Request):
    _private_plan_request(request)
    try:
        return await run_in_threadpool(load_report)
    except BenchmarkUnavailable:
        raise HTTPException(status_code=503, detail="Week13 固定驗證報告尚未產生或格式無效。") from None


@app.get("/api/dev/gemini-benchmark")
async def get_gemini_benchmark(request: Request):
    _private_plan_request(request)
    try:
        return await run_in_threadpool(load_gemini_report)
    except BenchmarkUnavailable:
        raise HTTPException(status_code=503, detail="Week13 Gemini 實測報告無法讀取。") from None


@app.get("/api/dev/safety-eval")
async def get_safety_eval(request: Request):
    _private_plan_request(request)
    try:
        return await run_in_threadpool(load_safety_report)
    except BenchmarkUnavailable:
        raise HTTPException(status_code=503, detail="Week14 安全評估報告尚未產生或格式無效。") from None


async def _record_operation(call, *args, **kwargs):
    try:
        return await run_in_threadpool(call, *args, **kwargs)
    except record_manager.RecordConflict:
        raise HTTPException(status_code=409, detail="修課資料已變更，請重新載入後再操作。") from None
    except OSError:
        raise HTTPException(status_code=503, detail="無法更新本機私人資料，請稍後重試。") from None


@app.get("/api/student-records/editor")
async def record_editor(request: Request):
    _private_plan_request(request)
    return await _record_operation(record_manager.get_editor)


@app.post("/api/student-records/istu/start")
async def start_istu_import(request: Request):
    _private_plan_request(request)
    if await _read_plan_json(request, 128) != {}:
        raise ValueError("匯入請求不可包含其他資料。")
    return JSONResponse(status_code=202, content=istu_import.manager.start())


@app.get("/api/student-records/istu/{import_id}")
async def get_istu_import(request: Request, import_id: str):
    _private_plan_request(request)
    try:
        return istu_import.manager.get(import_id)
    except istu_import.ImportNotFound:
        raise HTTPException(status_code=404, detail="找不到匯入工作。") from None


@app.get("/api/student-records/istu/{import_id}/captcha")
async def get_istu_captcha(request: Request, import_id: str):
    _private_plan_request(request)
    try:
        image = istu_import.manager.captcha(import_id)
    except istu_import.ImportNotFound:
        raise HTTPException(status_code=404, detail="找不到匯入工作。") from None
    except istu_import.ImportConflict:
        raise HTTPException(status_code=404, detail="驗證碼尚未可用，請重新載入狀態。") from None
    return Response(content=image, media_type="image/png", headers={"Cache-Control": "no-store"})


@app.post("/api/student-records/istu/{import_id}/verify")
async def verify_istu_captcha(request: Request, import_id: str):
    _private_plan_request(request)
    data = await _read_plan_json(request, 128)
    if set(data) != {"code", "challenge_revision"}:
        raise ValueError("驗證請求欄位不正確。")
    try:
        return JSONResponse(status_code=202, content=istu_import.manager.verify(
            import_id, data["code"], data["challenge_revision"]))
    except istu_import.ImportNotFound:
        raise HTTPException(status_code=404, detail="找不到匯入工作。") from None
    except istu_import.ImportConflict:
        raise HTTPException(status_code=409, detail="驗證碼已變更或正在處理，請重新載入狀態。") from None


@app.post("/api/student-records/istu/{import_id}/refresh")
async def refresh_istu_captcha(request: Request, import_id: str):
    _private_plan_request(request)
    if await _read_plan_json(request, 128) != {}:
        raise ValueError("更新驗證碼請求不可包含其他資料。")
    try:
        return JSONResponse(status_code=202, content=istu_import.manager.refresh(import_id))
    except istu_import.ImportNotFound:
        raise HTTPException(status_code=404, detail="找不到匯入工作。") from None
    except istu_import.ImportConflict:
        raise HTTPException(status_code=409, detail="驗證碼已變更或正在處理，請重新載入狀態。") from None


@app.delete("/api/student-records/istu/{import_id}")
async def cancel_istu_import(request: Request, import_id: str):
    _private_plan_request(request)
    try:
        return istu_import.manager.cancel(import_id)
    except istu_import.ImportNotFound:
        raise HTTPException(status_code=404, detail="找不到匯入工作。") from None


@app.post("/api/student-records/preview")
async def preview_records(request: Request):
    _private_plan_request(request)
    _validate_post_origin(request)
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 262144:
            raise ValueError("修課檔案不可超過 256 KB。")
    return await _record_operation(record_manager.preview_import, bytes(body))


@app.put("/api/student-records")
async def replace_records(request: Request):
    _private_plan_request(request)
    data = await _read_plan_json(request, 2 * 1024 * 1024)
    if set(data) != {"source_json", "preview_digest", "expected_version"} or not isinstance(data["source_json"], str):
        raise ValueError("請先預覽修課 JSON，再確認取代。")
    return await _record_operation(record_manager.replace_import, data["source_json"].encode("utf-8"),
                                   preview_digest=data["preview_digest"], expected_version=data["expected_version"])


@app.patch("/api/student-records/status")
async def correct_record_status(request: Request):
    _private_plan_request(request)
    data = await _read_plan_json(request)
    if set(data) != {"record_id", "status", "expected_version"}:
        raise ValueError("修課狀態欄位不正確。")
    return await _record_operation(record_manager.set_status, data["record_id"], data["status"],
                                   expected_version=data["expected_version"])


@app.patch("/api/student-records/category")
async def set_record_category(request: Request):
    _private_plan_request(request)
    data = await _read_plan_json(request)
    if set(data) != {"record_id", "category", "expected_version"}:
        raise ValueError("採計類別欄位不正確。")
    return await _record_operation(record_manager.set_category, data["record_id"], data["category"],
                                   expected_version=data["expected_version"])


@app.delete("/api/student-records/record")
async def remove_record(request: Request):
    _private_plan_request(request)
    data = await _read_plan_json(request)
    if set(data) != {"record_id", "expected_version"}:
        raise ValueError("請提供要刪除的修課紀錄與目前版本。")
    return await _record_operation(record_manager.remove_record, data["record_id"],
                                   expected_version=data["expected_version"])


@app.delete("/api/student-records")
async def clear_records(request: Request):
    _private_plan_request(request)
    data = await _read_plan_json(request)
    if set(data) != {"expected_version"}:
        raise ValueError("請提供目前修課資料版本。")
    return await _record_operation(record_manager.clear_records, expected_version=data["expected_version"])


@app.get("/api/preferences")
async def get_preferences(request: Request):
    _private_plan_request(request)
    return await run_in_threadpool(preferences.get_preferences)


@app.put("/api/preferences")
async def save_preferences(request: Request):
    _private_plan_request(request)
    data = await _read_plan_json(request)
    if set(data) != {"values", "expected_version"}:
        raise ValueError("偏好資料欄位不正確。")
    try:
        return await run_in_threadpool(preferences.save_planning_preferences, data["values"], expected_version=data["expected_version"])
    except record_manager.RecordConflict:
        raise HTTPException(status_code=409, detail="偏好已變更，請重新載入。") from None


@app.delete("/api/preferences")
async def clear_preferences(request: Request):
    _private_plan_request(request)
    data = await _read_plan_json(request)
    if set(data) != {"expected_version"}:
        raise ValueError("請提供目前偏好版本。")
    try:
        return await run_in_threadpool(preferences.reset_planning_preferences, expected_version=data["expected_version"])
    except record_manager.RecordConflict:
        raise HTTPException(status_code=409, detail="偏好已變更，請重新載入。") from None


@app.get("/api/agent/memory")
async def get_agent_memory(request: Request):
    _private_plan_request(request)
    return await run_in_threadpool(memory_agent.read)


@app.post("/api/agent/memory")
async def propose_agent_memory(request: Request):
    _private_plan_request(request)
    data = await _read_plan_json(request)
    if not {"message"} <= set(data) or not set(data) <= {"message", "expected_version", "session_id",
                                                        "gemini_enabled"}:
        raise ValueError("偏好訊息欄位不正確。")
    gemini_enabled = _gemini_consent(data)  # MemoryAgent records its own consent block.
    if type(data["message"]) is not str or ("expected_version" in data and
            (type(data["expected_version"]) is not int or data["expected_version"] < 0)) or (
            "session_id" in data and type(data["session_id"]) is not str):
        raise ValueError("偏好訊息欄位不正確。")
    try:
        return await run_in_threadpool(memory_agent.propose, data["message"],
                                       session_id=data.get("session_id"),
                                       expected_version=data.get("expected_version"),
                                       gemini_enabled=gemini_enabled)
    except record_manager.RecordConflict:
        raise HTTPException(status_code=409, detail="偏好已變更，請重新載入。") from None


@app.post("/api/agent/plan-save")
async def propose_plan_save(request: Request):
    """Gemini proposes saving the plan on screen; the student's button does the write."""
    _private_plan_request(request)
    data = await _read_plan_json(request)
    if set(data) != {"message", "plan", "gemini_enabled"} or type(data["gemini_enabled"]) is not bool:
        raise ValueError("保存提案欄位不正確。")
    return await run_in_threadpool(plan_save_agent.propose, data["message"], data["plan"],
                                   gemini_enabled=data["gemini_enabled"])


@app.post("/api/agent/memory/decide")
async def decide_agent_memory(request: Request):
    _private_plan_request(request)
    data = await _read_plan_json(request)
    if (set(data) != {"proposal_id", "approved"} or type(data["proposal_id"]) is not str
            or type(data["approved"]) is not bool):
        raise ValueError("偏好核准欄位不正確。")
    try:
        return await run_in_threadpool(memory_agent.decide, data["proposal_id"],
                                       approved=data["approved"])
    except record_manager.RecordConflict:
        raise HTTPException(status_code=409, detail="偏好已變更，請重新載入。") from None


@app.get("/api/graduation-gaps")
async def get_graduation_gaps(request: Request, entry_year: int = 112):
    _private_plan_request(request)
    records = await run_in_threadpool(student_records_payload)
    return await run_in_threadpool(gaps_payload, records, entry_year)


@app.get("/api/sources")
async def get_sources(request: Request):
    if not _local_same_origin_request(request, allow_empty_site=True):
        raise HTTPException(status_code=403, detail="只接受本機同源請求。")
    return await run_in_threadpool(sources_payload)


@app.get("/api/meta")
async def get_meta():
    _, registry, fixtures = await run_in_threadpool(load_data)
    courses = [
        {
            "course_id": source["course_id"],
            "title": source["course_title"],
            "title_en": source.get("course_title_en", ""),
            "course_code": source.get("course_code", ""),
            "credits": source["credits"],
            "category": source["category"],
            "term": source["term"],
            "url": source["original_url"],
        }
        for source in registry["sources"]
    ] + [
        # Courses with no syllabus this term: asked from their latest earlier syllabus.
        {"course_id": course["course_id"], "title": course["title"], "title_en": course["title_en"],
         "course_code": course["course_id"].removeprefix("past:"), "credits": course["credits"],
         "category": course["label"], "term": course["term"], "url": course["url"],
         "past_terms": course["past_terms"]}
        for course in past_courses()
    ]
    tool_descriptions = await run_in_threadpool(lambda: load_tool_host().list_tools())
    return {
        "source": registry["sources"][0],
        "courses": courses,
        "examples": [case["query"] for case in fixtures["queries"]],
        "tool_use": {
            "mcp_read_only": [tool["name"] for tool in tool_descriptions if tool["x-read-only"]],
            "host_writes": [tool["name"] for tool in tool_descriptions if not tool["x-read-only"]],
        },
    }


@app.get("/api/tools")
async def get_tools():
    response = await run_in_threadpool(
        lambda: McpServer(load_tool_host()).handle({"jsonrpc": "2.0", "id": "tools-list", "method": "tools/list"})
    )
    return response or {}


@app.post("/api/planning-workflow")
async def post_planning_workflow(request: Request):
    _private_plan_request(request, allow_empty_site=True)
    host = _validate_post_origin(request)
    if (
        not _valid_local_host(host)
        or request.headers.get("sec-fetch-site", "") not in {"", "none", "same-origin"}
    ):
        raise HTTPException(status_code=403, detail="只接受本機同源請求。")
    data = await _read_json(request)
    return await run_in_threadpool(planning_workflow, data)


@app.post("/api/course-comparison")
async def post_course_comparison(request: Request):
    _validate_post_origin(request)
    if not _local_same_origin_request(request):
        raise HTTPException(status_code=403, detail="只接受本機同源請求。")
    data = await _read_json(request)
    if not isinstance(data, dict) or set(data) != {"course_ids"}:
        raise ValueError("請選擇 2–4 門課進行比較。")
    return await run_in_threadpool(compare_courses, data["course_ids"])


@app.post("/api/agent/route")
async def post_agent_route(request: Request):
    _validate_post_origin(request)
    if not _local_same_origin_request(request):
        raise HTTPException(status_code=403, detail="只接受本機同源請求。")
    data = await _read_json(request)
    if (not isinstance(data, dict) or set(data) - {"question", "context", "current_course"}
            or "question" not in data):
        raise ValueError("請提供需求文字與可選的本輪對話脈絡。")
    route = await run_in_threadpool(route_request, data["question"], data.get("context", ""),
                                    data.get("current_course"))
    record_refusal("agent_route", route, data["question"])
    await _mark_taken(route)
    answer = await _graduation_answer(route, data["question"])
    return {**route, "answer": answer} if answer else route


async def _mark_taken(route: dict) -> None:
    """Say on this machine whether the course asked about or to schedule was already taken; Gemini never sees it."""
    course = route.get("course")
    if course and (route.get("choice") or {}).get("intent") in {"course_question", "semester_plan"}:
        reason = await run_in_threadpool(taken_reason, await _records(), course["course_id"])
        route["trace"]["private_data_read"] = True
        if reason:
            course["taken"] = reason


async def _graduation_answer(route: dict, question: str) -> str | None:
    """Answer a progress question from local records; Gemini never sees them."""
    if route.get("status") != "routed" or route.get("choice", {}).get("intent") != "graduation_progress":
        return None
    entry_year = (await run_in_threadpool(preferences.get_preferences))["entry_year"]
    return graduation_answer(await run_in_threadpool(gaps_payload, await _records(), entry_year), question)


@app.post("/api/agent/plan-edit")
async def post_agent_plan_edit(request: Request):
    _private_plan_request(request)
    payload = await _read_plan_json(request, 2048)
    if set(payload) - {"gemini_enabled"} != {"question"}:
        raise ValueError("調整需求欄位無效。")
    gemini_enabled = _gemini_consent(payload)  # plan_edit records its own consent block.
    return await run_in_threadpool(lambda: plan_edit(payload["question"], gemini_enabled=gemini_enabled))


@app.post("/api/agent/task-discuss")
async def post_agent_task_discuss(request: Request):
    _private_plan_request(request)
    payload = await _read_plan_json(request, 2048)
    if set(payload) != {"question", "task_id", "expected_revision", "consent"} or payload["consent"] is not True:
        raise ValueError("請確認這次要帶入所選任務資料。")
    if type(payload["expected_revision"]) is not int or payload["expected_revision"] < 1:
        raise ValueError("任務版本無效。")
    task = await run_in_threadpool(StudyTaskStore().get, payload["task_id"])
    if task["revision"] != payload["expected_revision"]:
        raise TaskConflict("任務版本已更新，請重新載入後確認。")
    return await run_in_threadpool(discuss_task, payload["question"], task)


def _personalize_advice(result: dict, records: dict) -> dict:
    """Check eligibility locally after generation: course cards never offer a course already taken."""
    container = result if isinstance(result.get("matches"), list) else result.get("matches") or {}
    if not container.get("matches"):
        return result
    if "trace" in result:
        result["trace"]["student_records_read"] = True
    reasons = record_reasons(records)
    available, excluded = [], []
    for course in container["matches"]:
        reason = reasons.get((course["title"], course["credits"]))
        if reason:
            excluded.append({"title": course["title"], "reason": reason})
        else:
            available.append(course)
    container["matches"] = available
    if excluded:
        result["excluded"] = excluded
        summary = "、".join(f"「{item['title']}」{item['reason']}" for item in excluded)
        container["notice"] = "已在本機核對修課紀錄，課程卡片略過 " + summary + "。"
    if excluded and not result.get("records_shared"):
        # Gemini did not know the statuses: drop only the clauses that point at a course already taken.
        # Clauses end at 。！？ or ；, so a taken course drops only its own clause.
        clauses = re.findall(r"[^。！？!?；;\n]+[。！？!?；;]?\n?", result.get("answer") or "")
        kept = "".join(part for part in clauses
                       if not any(item["title"] in part for item in excluded)).strip()
        kept = re.sub(r"[；;]$", "。", kept)
        if not kept or kept != (result.get("answer") or "").strip():
            said = {"已回報通過": "你已經修過", "正在修習": "你這學期正在修", "修課狀態待確認": "你的修課狀態還待確認："}
            taken = "；".join(f"{said.get(item['reason'], item['reason'])}「{item['title']}」" for item in excluded)
            result["answer"] = kept or (f"{taken}，"
                                        + ("下面還有其他相關課程可以參考。" if available else
                                           "要不要換個角度說說你想做到什麼？我再幫你找。"))
    return result


@app.post("/api/agent/team")
async def post_agent_team(request: Request):
    _validate_post_origin(request)
    if not _local_same_origin_request(request):
        raise HTTPException(status_code=403, detail="只接受本機同源請求。")
    data = await _read_json(request)
    allowed = {"message", "session_id", "context", "current_course", "gemini_enabled"}
    if not isinstance(data, dict) or set(data) - allowed or "message" not in data:
        raise ValueError("請提供需求與可選的對話脈絡、Gemini 選擇及 session 識別碼。")
    if "gemini_enabled" in data and type(data["gemini_enabled"]) is not bool:
        raise ValueError("gemini_enabled 必須是布林值。")
    result = await run_in_threadpool(
        lambda: coordinate_agents(
            data["message"], session_id=data.get("session_id"), context=data.get("context", ""),
            current_course=data.get("current_course"), gemini_enabled=data.get("gemini_enabled", False), advisor=advisor_chat,
        )
    )
    route = result.get("route") or {}
    await _mark_taken(route)
    if "trace" in result and route["trace"]["private_data_read"]:
        result["trace"]["student_records_read"] = True
    started = perf_counter()
    answer = await _graduation_answer(route, data["message"])
    if answer:
        checked = {"agent_id": "degree_progress", "label": "畢業進度專家", "status": "completed",
                   "model_requests": 0, "elapsed_ms": round((perf_counter() - started) * 1000, 2)}
        assignments = [*result["assignments"], checked]
        trace = {**result["trace"], "assignments": assignments, "student_records_read": True,
                 "elapsed_ms": round(result["trace"]["elapsed_ms"] + checked["elapsed_ms"], 2)}
        return {**result, "answer": answer, "assignments": assignments, "trace": trace}
    return _personalize_advice(result, await _records()) if result.get("matches") else result


@app.post("/api/advisor/chat")
async def post_advisor_chat(request: Request):
    _private_plan_request(request)
    data = await _read_plan_json(request)
    if (not isinstance(data, dict) or "message" not in data
            or set(data) - {"message", "session_id", "gemini_enabled"}):
        raise ValueError("請提供探索訊息與可選的對話識別碼。")
    gemini_enabled = _gemini_consent(data)  # AdvisorChat records its own consent block.
    result = await run_in_threadpool(lambda: advisor_chat.reply(data["message"], data.get("session_id"),
                                                              gemini_enabled=gemini_enabled))
    return _personalize_advice(result, await _records()) if result.get("matches", {}).get("matches") else result


@app.post("/api/interest-matches")
async def post_interest_matches(request: Request):
    _validate_post_origin(request)
    if not _local_same_origin_request(request):
        raise HTTPException(status_code=403, detail="只接受本機同源請求。")
    data = await _read_json(request)
    if not isinstance(data, dict) or not {"query"} <= set(data) or set(data) - {"query", "mode", "gemini_enabled"}:
        raise ValueError("請提供探索內容。")
    mode = data.get("mode", "offline")
    requested = mode == "gemini_enterprise"
    if not _gemini_consent(data, "interest_matches" if requested else None) and requested or is_crisis(data["query"]):
        mode = "offline"
    return await run_in_threadpool(interest_matches, data["query"], mode)


async def _records():
    return await run_in_threadpool(student_records_payload)


@app.post("/api/semester-plan")
async def post_semester_plan(request: Request):
    _private_plan_request(request)
    data = await _read_plan_json(request)
    return await run_in_threadpool(build_semester_plan_from_request, await _records(), data)


@app.get("/api/semester-plans")
async def list_semester_plans(request: Request):
    _private_plan_request(request)
    return {"plans": await run_in_threadpool(PlanStore().list, await _records())}


@app.get("/api/study-tasks")
async def list_study_tasks(request: Request):
    _private_plan_request(request)
    return {"tasks": await run_in_threadpool(StudyTaskStore().list)}


@app.post("/api/study-tasks")
async def create_study_task(request: Request):
    _private_plan_request(request)
    return await run_in_threadpool(StudyTaskStore().create, await _read_plan_json(request))


@app.get("/api/study-tasks/{task_id}")
async def get_study_task(request: Request, task_id: str):
    _private_plan_request(request)
    return await run_in_threadpool(StudyTaskStore().get, task_id)


@app.delete("/api/study-tasks/{task_id}")
async def delete_study_task(request: Request, task_id: str):
    _private_plan_request(request)
    payload = await _read_plan_json(request, 128)
    if set(payload) != {"expected_revision"}:
        raise ValueError("刪除學習任務的欄位無效。")
    await run_in_threadpool(StudyTaskStore().delete, task_id, payload["expected_revision"])
    return Response(status_code=204)


@app.post("/api/study-tasks/{task_id}/transition")
async def transition_study_task(request: Request, task_id: str):
    _private_plan_request(request)
    return await run_in_threadpool(StudyTaskStore().transition, task_id, await _read_plan_json(request))


@app.post("/api/semester-plans")
async def create_semester_plan(request: Request):
    _private_plan_request(request)
    payload = await _read_plan_json(request)
    return await run_in_threadpool(PlanStore().create, payload, await _records())


@app.post("/api/semester-plans/compare")
async def compare_saved_semester_plans(request: Request):
    _private_plan_request(request)
    plan_a_id, plan_b_id = comparison_ids(await _read_plan_json(request))
    return await run_in_threadpool(compare_stored_plans, PlanStore(), plan_a_id, plan_b_id, await _records())


@app.get("/api/semester-plans/{plan_id}")
@app.get("/api/semester-plans/{plan_id}/export")
async def get_semester_plan(request: Request, plan_id: str):
    _private_plan_request(request)
    return await run_in_threadpool(PlanStore().get, plan_id, await _records())


@app.get("/api/semester-plans/{plan_id}/diff")
async def compare_semester_plan(request: Request, plan_id: str):
    _private_plan_request(request)
    return await run_in_threadpool(PlanStore().diff, plan_id, await _records())


@app.put("/api/semester-plans/{plan_id}")
async def update_semester_plan(request: Request, plan_id: str):
    _private_plan_request(request)
    payload = await _read_plan_json(request)
    return await run_in_threadpool(PlanStore().update, plan_id, payload, await _records())


@app.delete("/api/semester-plans/{plan_id}")
async def delete_semester_plan(request: Request, plan_id: str):
    _private_plan_request(request)
    await run_in_threadpool(PlanStore().delete, plan_id)
    return Response(status_code=204)


@app.post("/mcp")
async def post_mcp(request: Request):
    _validate_post_origin(request)
    data = await _read_json(request)
    response = await run_in_threadpool(lambda: McpServer(load_tool_host()).handle(data))
    return Response(status_code=204) if response is None else _json(200, response)


@app.post("/api/tool-use")
async def post_tool_use(request: Request):
    _validate_post_origin(request)
    data = await _read_json(request)
    if not isinstance(data, dict) or not isinstance(data.get("tool"), str):
        raise ValueError("tool 必須是文字。")
    if "confirmation_digest" in data and type(data["confirmation_digest"]) is not str:
        raise ValueError("confirmation_digest 必須是文字。")
    result = await run_in_threadpool(
        lambda: tool_use_result(data["tool"], data.get("arguments", {}), confirmed=data.get("confirmed") is True,
                                confirmation_digest=data.get("confirmation_digest"))
    )
    error = result.get("error")
    if error:
        status = 409 if error["code"] in {"CONFIRMATION_REQUIRED", "CONFIRMATION_MISMATCH",
                                          "IDEMPOTENCY_KEY_REUSED"} else 400
        return _json(status, result)
    return result


@app.post("/api/ask")
async def post_ask(request: Request):
    _validate_post_origin(request)
    data = await _read_json(request)
    if not isinstance(data, dict) or not isinstance(data.get("question"), str):
        raise ValueError("question 必須是文字。")
    mode = data.get("mode", "offline")
    requested = mode == "gemini_enterprise"
    if not _gemini_consent(data, "course_qa" if requested else None) and requested:
        mode = "offline"
    return await run_in_threadpool(
        answer_question,
        data["question"],
        mode,
        data.get("course_id", "computer-graphics"),
        data.get("executor", "langgraph"),
    )


@app.api_route("/{path:path}", methods=["GET", "POST"])
async def fallback(request: Request, path: str):
    full_path = f"/{path}"
    if request.method == "POST":
        return _json(404, {"error": "找不到 API。"})
    if full_path == "/api" or full_path.startswith("/api/") or full_path == "/mcp" or full_path.startswith("/mcp/"):
        return _json(404, {"error": "找不到 API。"})
    return _serve_frontend(request)


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="本機課綱 RAG 問答介面")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if args.host not in ("127.0.0.1", "localhost", "::1"):
        parser.error("此展示服務只允許本機位址；請勿直接公開部署。")
    print(f"Open http://{args.host}:{args.port}", flush=True)
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
