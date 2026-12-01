"""Contract objects as plain JSON values. An unknown is shown as one, never as null or 0."""

from __future__ import annotations

import dataclasses
from enum import Enum
from typing import Any

from shopping_mcp.contract.states import CapabilityStatus, Outcome, Unknown


def plain(value: Any) -> Any:
    if isinstance(value, Unknown):
        return {"unknown": True, "reason": value.reason}
    if isinstance(value, Outcome):
        return {
            "status": value.availability.value,
            "reason": value.reason,
            "empty": value.is_empty,  # supported, and nothing was found
            "value": plain(value.value),
        }
    if isinstance(value, CapabilityStatus):
        return {"status": value.availability.value, "reason": value.reason}
    if isinstance(value, Enum):
        return value.value
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {f.name: plain(getattr(value, f.name)) for f in dataclasses.fields(value)}
    if isinstance(value, dict):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, list | tuple | set | frozenset):
        return [plain(v) for v in value]
    return value
