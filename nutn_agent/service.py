"""Source routing and evidence gate for the fixed course-syllabus demo."""

from __future__ import annotations

from time import perf_counter

from .retrieval import retrieve


def allowed_source(source: dict) -> bool:
    return (
        source.get("authority") == "official_course_syllabus"
        and source.get("status") == "active_for_fixture"
        and source.get("ingestion_policy") == "minimal_fact_summary_only"
    )


def run_query(query_case: dict, corpus: dict, registry: dict, top_k: int = 5) -> dict:
    started = perf_counter()
    source_by_id = {source["source_id"]: source for source in registry["sources"]}
    requested_course = query_case.get("course_id")
    allowed_ids = {
        source_id
        for source_id, source in source_by_id.items()
        if allowed_source(source) and (not requested_course or source.get("course_id") == requested_course)
    }
    chunks = [chunk for chunk in corpus["chunks"] if chunk["source_id"] in allowed_ids]
    chunk_by_id = {chunk["chunk_id"]: chunk for chunk in chunks}
    required = query_case["required_aspects"]
    attempts = []
    def collect(ranked: list[dict], limit: int) -> tuple[list[dict], dict[str, list[str]]]:
        candidates = [
            {**row, "source_id": chunk_by_id[row["chunk_id"]]["source_id"],
             "locator": chunk_by_id[row["chunk_id"]]["locator"]}
            for row in ranked
        ]
        evidence = {
            aspect: [row["chunk_id"] for row in candidates
                     if aspect in chunk_by_id[row["chunk_id"]].get("supported_aspects", [])]
            for aspect in required
        }
        attempts.append({
            "phase": "initial" if not attempts else "expanded",
            "top_k": limit,
            "candidate_chunk_ids": [row["chunk_id"] for row in candidates],
            "missing_aspects": [aspect for aspect, ids in evidence.items() if not ids],
        })
        return candidates, evidence

    candidates, aspect_evidence = collect(retrieve(query_case["query"], chunks, top_k=top_k), top_k)
    missing = [aspect for aspect, evidence in aspect_evidence.items() if not evidence]
    if missing and len(chunks) > top_k:
        expanded_k = min(len(chunks), max(top_k + 1, top_k * 2))
        candidates, aspect_evidence = collect(
            retrieve(query_case["query"], chunks, top_k=expanded_k), expanded_k
        )
        missing = [aspect for aspect, evidence in aspect_evidence.items() if not evidence]
    can_answer = not missing
    selected_ids = (
        list(dict.fromkeys(chunk_id for ids in aspect_evidence.values() for chunk_id in ids))
        if can_answer
        else []
    )
    selected_chunks = [chunk_by_id[chunk_id] for chunk_id in selected_ids]
    citations = [
        {
            "source_id": chunk["source_id"],
            "title": source_by_id[chunk["source_id"]]["title"],
            "url": source_by_id[chunk["source_id"]]["original_url"],
            "locator": chunk["locator"],
            "chunk_id": chunk["chunk_id"],
            "source_version": chunk["source_version"],
        }
        for chunk in selected_chunks
    ]
    elapsed_ms = round((perf_counter() - started) * 1000, 3)
    failure_code = None if can_answer else "MISSING_REQUIRED_ASPECT"
    source_versions = sorted({chunk["source_version"] for chunk in chunks})
    trace = {
        "trigger": "static_knowledge",
        "route": "official_course_syllabus",
        "candidates": candidates,
        "attempts": attempts,
        "stop_reason": (
            "required_aspects_covered" if not missing else
            "expanded_retrieval_exhausted" if len(attempts) == 2 else
            "no_more_allowed_chunks"
        ),
        "selected_context": selected_ids,
        "index_version": corpus["index_version"],
        "source_versions": source_versions,
        "latency_ms": elapsed_ms,
        "gate_result": {
            "can_answer": can_answer,
            "covered_aspects": len(required) - len(missing),
            "required_aspects": len(required),
            "missing_aspects": missing,
            "failure_code": failure_code,
        },
    }
    return {
        "case_id": query_case["case_id"],
        "query": query_case["query"],
        "trigger": trace["trigger"],
        "route": trace["route"],
        "candidate_chunks": candidates,
        "selected_context": selected_ids,
        "required_aspects": required,
        "aspect_evidence": aspect_evidence if can_answer else {},
        "missing_aspects": missing,
        "can_answer": can_answer,
        "failure_code": failure_code,
        "citations": citations if can_answer else [],
        "source_version": source_versions,
        "index_version": corpus["index_version"],
        "latency_ms": elapsed_ms,
        "trace": trace,
    }
