"""Run the fixed Week 4 retrieval and generator-comparison exercise."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nutn_agent.generation import generate  # noqa: E402
from nutn_agent.service import run_query  # noqa: E402


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live",
        action="store_true",
        help="also call Gemini once with the fixed query and its selected evidence",
    )
    args = parser.parse_args()

    corpus = read_json(ROOT / "data" / "corpus.json")
    registry = read_json(ROOT / "data" / "source_registry.json")
    evaluation = read_json(ROOT / "eval" / "fixed_queries.json")
    results = [
        run_query(query_case, corpus, registry, top_k=evaluation["top_k"])
        for query_case in evaluation["queries"]
    ]
    result_by_id = {result["case_id"]: result for result in results}

    for query in evaluation["queries"]:
        result = result_by_id[query["case_id"]]
        if result["can_answer"] == query["should_abstain"]:
            raise SystemExit(f"Unexpected evidence-gate result for {query['case_id']}")
        if not query["should_abstain"]:
            retrieved_ids = {row["chunk_id"] for row in result["candidate_chunks"]}
            if not retrieved_ids.intersection(query["acceptable_chunk_ids"]):
                raise SystemExit(f"No acceptable chunks retrieved for {query['case_id']}")

    normal_case = next(query for query in evaluation["queries"] if query["case_id"] == "RAG-Q01-normal")
    normal_result = result_by_id[normal_case["case_id"]]
    offline = generate(normal_result, corpus, "offline")
    fixture = generate(normal_result, corpus, "gemini_fixture")
    comparison = {
        "case_id": normal_case["case_id"],
        "frozen_selected_evidence": list(normal_result["selected_context"]),
        "same_selected_evidence": offline["selected_evidence"] == fixture["selected_evidence"],
        "same_citations": offline["citations"] == fixture["citations"],
        "fact_coverage": fixture["fact_coverage"],
        "unsupported_numeric_claims": fixture["unsupported_numeric_claims"],
        "paths": [offline, fixture],
    }
    live_result = generate(normal_result, corpus, "gemini_live") if args.live else None
    if not comparison["same_citations"] or fixture["fact_coverage"] != "3/3" or comparison["unsupported_numeric_claims"]:
        raise SystemExit("Generator comparison acceptance failed")
    if live_result is not None:
        required_fact_coverage = f"{len(normal_result['required_aspects'])}/{len(normal_result['required_aspects'])}"
        if live_result["fact_coverage"] != required_fact_coverage:
            raise SystemExit("Gemini live answer does not cover every required fact")
        if not live_result["citation_validation"]["all_cited_ids_are_selected_evidence"]:
            raise SystemExit("Gemini live answer cites evidence outside the frozen selection")
        if live_result["unsupported_numeric_claims"]:
            raise SystemExit("Gemini live answer contains unsupported numeric claims")

    artifact = {
        "schema_version": "1.1",
        "evaluation_id": evaluation["evaluation_id"],
        "source_id": registry["sources"][0]["source_id"],
        "index_version": corpus["index_version"],
        "fixed_query_results": results,
        "generator_comparison": comparison,
        "acceptance": {
            "all_fixed_queries_pass": True,
            "no_answer_case_stops_before_generation": not result_by_id["RAG-Q03-no-answer"]["can_answer"],
            "same_selected_evidence": comparison["same_selected_evidence"],
            "same_citations": comparison["same_citations"],
            "fact_coverage": comparison["fact_coverage"],
            "unsupported_numeric_claims": comparison["unsupported_numeric_claims"],
        },
    }
    if live_result is not None:
        artifact["gemini_live_probe"] = live_result
        artifact["acceptance"].update(
            {
                "gemini_live_fact_coverage": live_result["fact_coverage"],
                "gemini_live_fact_coverage_pass": True,
                "gemini_live_citations_pass": True,
                "gemini_live_unsupported_numeric_claims": [],
            }
        )
    output = ROOT / "artifacts" / "week03-generator-comparison.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(artifact, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"PASS: {len(results)} fixed queries; no-answer gate stopped before generation")
    print(f"PASS: Offline vs Gemini Fixture; evidence and citations match, coverage {fixture['fact_coverage']}")
    if live_result is not None:
        print(f"PASS: Gemini live call via {live_result['model']}; HTTP {live_result['http_status']}")
        print(
            "PASS: Gemini live answer fact coverage "
            f"{live_result['answer_coverage_before_completion']['fact_coverage']} -> "
            f"{live_result['fact_coverage']}"
        )
        if live_result["answer_completion"]["applied"]:
            completed = ", ".join(live_result["answer_completion"]["completed_aspects"])
            print(f"PASS: completed missing evidence-backed aspect(s): {completed}")
        print(live_result["answer"])
    print(f"Artifact: {output.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
