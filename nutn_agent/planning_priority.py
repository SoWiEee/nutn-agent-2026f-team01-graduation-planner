"""Shared, strict validation of the two supported planning priority policies."""

from typing import Literal, cast


PriorityPolicy = Literal["required_first", "selected_first"]
DEFAULT_PRIORITY_POLICY: PriorityPolicy = "required_first"


def validate_priority_policy(value: object) -> PriorityPolicy:
    if type(value) is not str or value not in {"required_first", "selected_first"}:
        raise ValueError("priority_policy 須為 required_first 或 selected_first。")
    return cast(PriorityPolicy, value)
