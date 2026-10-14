"""Local same-origin API and production static entrypoint for the Vue app."""

from __future__ import annotations

import json
import mimetypes
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .generation import GenerationError, generate
from .mcp import McpServer
from .orchestration import execute
from .course_comparison import compare_courses
from .course_recommendation import interest_matches
from .planning_workflow import planning_workflow
from .semester_planner import build_semester_plan
from .service import run_query
from .student_records import sources_payload, student_records_payload
from .tool_use import ToolError, load_tool_host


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


def load_data() -> tuple[dict, dict, dict]:
    return tuple(
        json.loads((ROOT / path).read_text(encoding="utf-8"))
        for path in ("data/corpus.json", "data/source_registry.json", "eval/fixed_queries.json")
    )


def tool_use_result(tool: str, arguments: object, *, confirmed: bool = False) -> dict:
    """Run one host-mediated tool call and keep the evidence chain in the response."""
    try:
        result = load_tool_host().call(tool, arguments, confirmed=confirmed)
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
    q = question.casefold()
    if any(term in q for term in ("畢業", "已修", "還差", "未來開課", "下學期", "授課老師", "教授")):
        return None
    if any(term in q for term in ("unity", "3d 遊戲", "指定作品", "一定要做")):
        aspects = ["project_format"]
    else:
        aspects = []
        for aspect, terms in (
            ("course_approach", ("opengl", "怎麼學", "教學", "目標")),
            ("course_topics", ("學什麼", "學到", "內容", "主題", "技術", "知識")),
            ("final_outcome", ("期末", "成果", "做出", "專題")),
            ("assessment", ("評分", "成績", "評量", "比例")),
            ("course_identity", ("學分", "必修", "選修")),
            ("prerequisites", ("先備", "前置", "基礎")),
            ("weekly_sequence", ("每週", "進度", "順序")),
        ):
            if any(term in q for term in terms):
                aspects.append(aspect)
    if not aspects:
        return None
    return {"case_id": "web-custom", "query": question, "required_aspects": aspects}


def answer_question(question: str, mode: str = "offline", course_id: str = "computer-graphics", executor: str = "manual") -> dict:
    if not isinstance(question, str) or not question.strip() or len(question) > 500:
        raise ValueError("問題需為 1–500 個字元。")
    if mode not in ("offline", "gemini_enterprise"):
        raise ValueError("不支援的回答模式。")
    if executor not in ("manual", "langgraph"):
        raise ValueError("不支援的執行器。")
    if not isinstance(course_id, str) or not course_id:
        raise ValueError("course_id 必須是非空文字。")

    def stopped(status, reason, state, generation=None):
        return {"response": {
            "status": status, "reason": reason, "answer": None,
            "retrieval": state.get("retrieval"), "generation": generation,
            "tool_use": state.get("read_tool"),
        }}

    def prepare(state):
        corpus, registry, fixtures = load_data()
        case = classify_question(question.strip(), fixtures)
        if case is None:
            return stopped(
                "unsupported",
                "目前只支援已收錄課程的內容、期末成果、評量、學分與先備知識等問題；無法從問題判定需要查哪個面向。",
                state,
            )
        return {"case": case, "corpus": corpus, "registry": registry, "fixtures": fixtures}

    def read(state):
        read_tool = tool_use_result("read_course_data", {"course_id": course_id})
        if read_tool["status"] != "tool_executed":
            return stopped("tool_failed", "讀取課程資料工具失敗，系統已停止 RAG 檢索。",
                           {"read_tool": read_tool}, {"mode": mode, "llm_actually_called": False})
        corpus, registry = _corpus_from_read_tool(state["corpus"], state["registry"], read_tool["result"])
        return {"read_tool": read_tool, "corpus": corpus, "registry": registry}

    def retrieve(state):
        result = run_query(state["case"], state["corpus"], state["registry"], top_k=state["fixtures"]["top_k"])
        return {"result": result, "retrieval": _retrieval_details(state, result)}

    def gate(state):
        if not state["result"]["can_answer"]:
            return stopped("insufficient_evidence", "前 3 個檢索片段沒有覆蓋所有必要面向；系統已停止生成，不代表課綱肯定沒有這項資訊。",
                           state, {"mode": mode, "llm_actually_called": False})
        return {}

    def summarize(state):
        try:
            generated = generate(state["result"], state["corpus"], mode=mode)
        except RuntimeError as exc:
            return stopped("generation_failed", str(exc), state,
                           {"mode": mode, "llm_actually_called": getattr(exc, "request_sent", False)})
        return {"response": {
            "status": "answered",
            "reason": "必要面向都有檢索證據。" + ("已完成 Gemini Enterprise 生成與事實覆蓋檢查。" if mode == "gemini_enterprise" else "目前顯示原始證據摘要，未呼叫 LLM。"),
            "answer": generated["answer"], "retrieval": state["retrieval"], "tool_use": state["read_tool"],
            "generation": {key: generated.get(key) for key in (
                "mode", "provider", "model", "llm_actually_called", "usage", "provider_call_state",
                "fact_coverage", "citation_validation", "answer_completion", "unsupported_numeric_claims",
            )},
        }}

    return execute({"prepare": prepare, "read_course": read, "retrieve": retrieve,
                    "evidence_gate": gate, "generate": summarize}, executor)


def _retrieval_details(state: dict, result: dict) -> dict:
    corpus, case, fixtures = state["corpus"], state["case"], state["fixtures"]
    chunk_by_id = {chunk["chunk_id"]: chunk for chunk in corpus["chunks"]}
    candidates = [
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
        "top_k": fixtures["top_k"], "index_version": result["index_version"],
        "latency_ms": result["latency_ms"], "required_aspects": case["required_aspects"],
        "aspect_evidence": evidence, "covered": sum(bool(ids) for ids in evidence.values()),
        "total": len(evidence), "missing_aspects": result["missing_aspects"],
        "candidates": candidates, "selected_context": result["selected_context"], "citations": result["citations"],
    }




class Handler(BaseHTTPRequestHandler):
    def _send(self, status: HTTPStatus, body: bytes, content_type: str, *, cache_control: str = "no-store") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache_control)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'self'")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: HTTPStatus, payload: dict) -> None:
        self._send(status, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _local_same_origin_request(self) -> bool:
        host = self.headers.get("Host", "")
        try:
            parsed = urlsplit(f"http://{host}")
            valid_host = parsed.hostname in {"127.0.0.1", "localhost", "::1"} and parsed.port is not None and not parsed.username and not parsed.password and not parsed.path and not parsed.query and not parsed.fragment
        except ValueError:
            valid_host = False
        origin = self.headers.get("Origin")
        site = self.headers.get("Sec-Fetch-Site", "")
        return valid_host and site in {"none", "same-origin"} and (not origin or origin == f"http://{host}")

    def _serve_frontend(self, path: str) -> None:
        if not FRONTEND_DIST.is_dir():
            self._json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": "前端尚未建置，請在 frontend 執行 vp build。"})
            return
        relative = "index.html" if path in SPA_ROUTES else path.lstrip("/")
        root = FRONTEND_DIST.resolve()
        candidate = (root / relative).resolve()
        try:
            candidate.relative_to(root)
        except ValueError:
            self._json(HTTPStatus.NOT_FOUND, {"error": "找不到頁面。"})
            return
        if not candidate.is_file():
            self._json(HTTPStatus.NOT_FOUND, {"error": "找不到頁面。"})
            return
        mime, _ = mimetypes.guess_type(candidate.name)
        mime = mime or "application/octet-stream"
        is_binary = not mime.startswith("text/") and mime not in {"application/javascript", "application/json", "image/svg+xml"}
        content_type = mime if is_binary else f"{mime}; charset=utf-8"
        cache_control = "public, max-age=31536000, immutable" if "/assets/" in path else "no-store"
        self._send(HTTPStatus.OK, candidate.read_bytes(), content_type, cache_control=cache_control)

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if path == "/api/student-records":
            if not self._local_same_origin_request():
                self._json(HTTPStatus.FORBIDDEN, {"error": "只接受本機同源請求。"})
                return
            self._json(HTTPStatus.OK, student_records_payload())
            return
        if path == "/api/sources":
            host = self.headers.get("Host", "")
            try:
                parsed = urlsplit(f"http://{host}")
                valid_host = parsed.hostname in {"127.0.0.1", "localhost", "::1"} and parsed.port is not None and not parsed.username and not parsed.password and not parsed.path and not parsed.query and not parsed.fragment
            except ValueError:
                valid_host = False
            origin = self.headers.get("Origin")
            site = self.headers.get("Sec-Fetch-Site", "")
            if not valid_host or (origin and origin != f"http://{host}") or site not in {"", "none", "same-origin"}:
                self._json(HTTPStatus.FORBIDDEN, {"error": "只接受本機同源請求。"})
                return
            self._json(HTTPStatus.OK, sources_payload())
            return
        if path == "/api/meta":
            _, registry, fixtures = load_data()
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
            ]
            self._json(HTTPStatus.OK, {
                "source": registry["sources"][0],
                "courses": courses,
                "examples": [case["query"] for case in fixtures["queries"]],
                "tool_use": {
                    "mcp_read_only": [tool["name"] for tool in load_tool_host().list_tools() if tool["x-read-only"]],
                    "host_writes": [tool["name"] for tool in load_tool_host().list_tools() if not tool["x-read-only"]],
                },
            })
            return
        if path == "/api/tools":
            response = McpServer(load_tool_host()).handle({"jsonrpc": "2.0", "id": "tools-list", "method": "tools/list"})
            self._json(HTTPStatus.OK, response or {})
            return
        if path == "/api" or path.startswith("/api/") or path == "/mcp" or path.startswith("/mcp/"):
            self._json(HTTPStatus.NOT_FOUND, {"error": "找不到 API。"})
            return
        self._serve_frontend(path)

    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        if path not in ("/api/ask", "/api/tool-use", "/api/planning-workflow",
                        "/api/course-comparison", "/api/interest-matches", "/api/semester-plan", "/mcp"):
            self._json(HTTPStatus.NOT_FOUND, {"error": "找不到 API。"})
            return
        try:
            origin = self.headers.get("Origin")
            host = self.headers.get("Host", "")
            if origin and origin not in (f"http://{host}", f"https://{host}"):
                self._json(HTTPStatus.FORBIDDEN, {"error": "只接受同源頁面的請求。"})
                return
            if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                self._json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "請使用 application/json。"})
                return
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 4096:
                raise ValueError("請送出小於 4 KB 的 JSON 問題。")
            data = json.loads(self.rfile.read(size))
            if path == "/api/planning-workflow":
                try:
                    parsed = urlsplit(f"http://{host}")
                    valid_host = parsed.hostname in {"127.0.0.1", "localhost", "::1"} and parsed.port is not None and not parsed.username and not parsed.password and not parsed.path and not parsed.query and not parsed.fragment
                except ValueError:
                    valid_host = False
                if not valid_host or self.headers.get("Sec-Fetch-Site", "") not in {"", "none", "same-origin"}:
                    self._json(HTTPStatus.FORBIDDEN, {"error": "只接受本機同源請求。"})
                    return
                self._json(HTTPStatus.OK, planning_workflow(data))
                return
            if path in ("/api/course-comparison", "/api/interest-matches", "/api/semester-plan"):
                if not self._local_same_origin_request():
                    self._json(HTTPStatus.FORBIDDEN, {"error": "只接受本機同源請求。"})
                    return
                if path == "/api/course-comparison":
                    if not isinstance(data, dict) or set(data) != {"course_ids"}:
                        raise ValueError("請選擇 2–4 門課進行比較。")
                    self._json(HTTPStatus.OK, compare_courses(data["course_ids"]))
                elif path == "/api/interest-matches":
                    if not isinstance(data, dict) or not {"query"} <= set(data) or set(data) - {"query", "mode"}:
                        raise ValueError("請提供探索內容。")
                    self._json(HTTPStatus.OK, interest_matches(data["query"], data.get("mode", "offline")))
                elif path == "/api/semester-plan":
                    if not isinstance(data, dict) or set(data) - {"max_credits", "term_count", "start_term"}:
                        raise ValueError("規劃參數包含不支援的欄位。")
                    self._json(HTTPStatus.OK, build_semester_plan(
                        student_records_payload(),
                        max_credits=data.get("max_credits", 15),
                        term_count=data.get("term_count", 6),
                        start_term=data.get("start_term"),
                    ))
                return
            if path == "/mcp":
                response = McpServer(load_tool_host()).handle(data)
                if response is None:
                    self._send(HTTPStatus.NO_CONTENT, b"", "application/json")
                else:
                    self._json(HTTPStatus.OK, response)
                return
            if path == "/api/tool-use":
                if not isinstance(data, dict) or not isinstance(data.get("tool"), str):
                    raise ValueError("tool 必須是文字。")
                result = tool_use_result(
                    data["tool"],
                    data.get("arguments", {}),
                    confirmed=data.get("confirmed") is True,
                )
                error = result.get("error")
                if error:
                    status = HTTPStatus.CONFLICT if error["code"] in {
                        "CONFIRMATION_REQUIRED", "IDEMPOTENCY_KEY_REUSED"
                    } else HTTPStatus.BAD_REQUEST
                    self._json(status, result)
                else:
                    self._json(HTTPStatus.OK, result)
                return
            if not isinstance(data, dict) or not isinstance(data.get("question"), str):
                raise ValueError("question 必須是文字。")
            result = answer_question(
                data["question"],
                data.get("mode", "offline"),
                data.get("course_id", "computer-graphics"),
                data.get("executor", "manual"),
            )
            self._json(HTTPStatus.OK, result)
        except (ValueError, json.JSONDecodeError) as exc:
            self._json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except GenerationError as exc:
            self._json(HTTPStatus.BAD_GATEWAY, {"error": str(exc)})
        except Exception:
            self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "服務暫時無法處理問題，請稍後再試。"})


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="本機課綱 RAG 問答介面")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if args.host not in ("127.0.0.1", "localhost", "::1"):
        parser.error("此展示服務只允許本機位址；請勿直接公開部署。")
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Open http://{args.host}:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()


if __name__ == "__main__":
    main()
