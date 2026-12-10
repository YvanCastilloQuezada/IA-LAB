from __future__ import annotations

import csv
import io
import shutil
import subprocess
from datetime import datetime, timezone
from typing import Any


def _optional_int(value: str) -> int | None:
    value = value.strip()
    if not value or value.upper() in {"N/A", "[N/A]", "NOT SUPPORTED"}:
        return None
    try:
        return int(float(value))
    except ValueError:
        return None


def read_gpu_snapshot() -> dict[str, Any]:
    captured_at = datetime.now(timezone.utc).isoformat()
    executable = shutil.which("nvidia-smi")
    if not executable:
        return {"available": False, "source": "nvidia-smi", "captured_at": captured_at,
                "reason": "nvidia-smi no está instalado o no está en PATH", "devices": []}
    query = [
        executable,
        "--query-gpu=uuid,name,memory.total,memory.used,memory.free,utilization.gpu,temperature.gpu,driver_version",
        "--format=csv,noheader,nounits",
    ]
    try:
        result = subprocess.run(query, capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"available": False, "source": "nvidia-smi", "captured_at": captured_at,
                "reason": str(exc), "devices": []}
    if result.returncode != 0:
        return {"available": False, "source": "nvidia-smi", "captured_at": captured_at,
                "reason": result.stderr.strip() or "nvidia-smi falló", "devices": []}

    devices: list[dict[str, Any]] = []
    for row in csv.reader(io.StringIO(result.stdout)):
        if len(row) != 8:
            continue
        uuid, name, total, used, free, utilization, temperature, driver = [
            part.strip() for part in row
        ]
        if not uuid or not name:
            continue
        devices.append({
            "uuid": uuid, "name": name,
            "memory_total_mib": _optional_int(total),
            "memory_used_mib": _optional_int(used),
            "memory_free_mib": _optional_int(free),
            "utilization_percent": _optional_int(utilization),
            "temperature_c": _optional_int(temperature),
            "driver_version": driver or None,
        })
    return {"available": True, "source": "nvidia-smi", "captured_at": captured_at,
            "devices": devices}
