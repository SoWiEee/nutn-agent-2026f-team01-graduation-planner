"""Two schedulers for the same bounded, read-only question workflow; LangGraph is the default."""

from importlib.metadata import version
from time import perf_counter
from typing import TypedDict
from uuid import uuid4

from . import safety_audit


class QuestionState(TypedDict, total=False):
    case: dict
    corpus: dict
    registry: dict
    fixtures: dict
    read_tool: dict
    result: dict
    retrieval: dict
    response: dict
    rewrite_requests: int
    semantic_rewrite: dict


def execute(nodes: dict, executor: str) -> dict:
    started = perf_counter()
    trace = []

    def measured(name, action):
        def node(state):
            tick = perf_counter()
            update = action(state)
            trace.append({"name": name, "status": update.get("response", {}).get("status", "passed"),
                          "elapsed_ms": round((perf_counter() - tick) * 1000, 3)})
            return update
        return node

    steps = {name: measured(name, action) for name, action in nodes.items()}
    framework_version = None
    if executor == "manual":
        state = {}
        for action in steps.values():
            state.update(action(state))
            if "response" in state:
                break
    else:
        from langgraph.graph import END, START, StateGraph
        from langsmith import tracing_context

        framework_version = version("langgraph")
        graph = StateGraph(QuestionState)  # ty: ignore[invalid-argument-type]  # LangGraph accepts TypedDict schemas.
        names = list(steps)
        for name, action in steps.items():
            graph.add_node(name, action)
        graph.add_edge(START, names[0])
        for index, name in enumerate(names):
            next_node = names[index + 1] if index + 1 < len(names) else END
            graph.add_conditional_edges(name, lambda state, target=next_node: END if "response" in state else target)
        with tracing_context(enabled=False):  # Questions and syllabus text never go to LangSmith.
            state = graph.compile().invoke({})
    response = state["response"]
    response["orchestration"] = {
        "executor": executor, "run_id": safety_audit.request_id() or str(uuid4()), "framework_version": framework_version,
        "elapsed_ms": round((perf_counter() - started) * 1000, 3), "nodes": trace,
        "stop_reason": response["status"],
        "model_requests": (response.get("generation") or {}).get("model_requests", int(bool((response.get("generation") or {}).get("llm_actually_called")))),
        "retries": (response.get("generation") or {}).get("retries", 0),
    }
    return response
