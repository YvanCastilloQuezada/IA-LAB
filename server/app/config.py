from __future__ import annotations

import json
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class RuntimeConfig:
    id: str
    label: str
    base_url: str
    gpu_uuid: str | None = None
    enabled: bool = True


def load_runtimes() -> list[RuntimeConfig]:
    raw = os.getenv("IA_LAB_RUNTIMES_JSON", "[]")
    try:
        items = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError("IA_LAB_RUNTIMES_JSON must be valid JSON") from exc
    if not isinstance(items, list):
        raise RuntimeError("IA_LAB_RUNTIMES_JSON must contain a JSON array")
    runtimes: list[RuntimeConfig] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        rid, url = item.get("id"), item.get("base_url")
        if not isinstance(rid, str) or not rid.strip():
            continue
        if not isinstance(url, str) or not url.startswith(("http://", "https://")):
            continue
        runtimes.append(RuntimeConfig(
            id=rid,
            label=str(item.get("label") or rid),
            base_url=url.rstrip("/"),
            gpu_uuid=item.get("gpu_uuid"),
            enabled=item.get("enabled", True) is True,
        ))
    return runtimes
