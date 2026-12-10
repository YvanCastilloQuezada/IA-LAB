from __future__ import annotations

import csv
import io
import shutil
import subprocess
from datetime import datetime, timezone
from typing import Any


def _optional_int(value: str) -> int | None:
    value = value.strip()
    if not value or value.upper() in {"N/A", "[N/A]", "NOT SUPPORTED", "[NOT SUPPORTED]"}:
        return None
    try:
        return int(float(value.split()[0]))
    except (ValueError, IndexError):
        return None


def _optional_float(value: str) -> float | None:
    value = value.strip()
    if not value or value.upper() in {"N/A", "[N/A]", "NOT SUPPORTED", "[NOT SUPPORTED]"}:
        return None
    try:
        return float(value.split()[0])
    except (ValueError, IndexError):
        return None


def _run_query(executable: str, query: str) -> tuple[bool, str]:
    try:
        result = subprocess.run(
            [executable, query, "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    if result.returncode != 0:
        return False, result.stderr.strip() or "nvidia-smi falló"
    return True, result.stdout


def read_gpu_snapshot() -> dict[str, Any]:
    captured_at = datetime.now(timezone.utc).isoformat()
    executable = shutil.which("nvidia-smi")
    if not executable:
        return {"available": False, "source": "nvidia-smi", "captured_at": captured_at,
                "reason": "nvidia-smi no está instalado o no está en PATH", "devices": []}

    fields = (
        "uuid,name,memory.total,memory.used,memory.free,utilization.gpu,"
        "temperature.gpu,driver_version,pstate,fan.speed,power.draw,"
        "clocks.current.graphics,clocks.current.sm,clocks.current.memory,"
        "pcie.link.gen.current,pcie.link.width.current"
    )
    ok, output = _run_query(executable, f"--query-gpu={fields}")
    if not ok:
        return {"available": False, "source": "nvidia-smi", "captured_at": captured_at,
                "reason": output, "devices": []}

    devices: list[dict[str, Any]] = []
    by_uuid: dict[str, dict[str, Any]] = {}
    for row in csv.reader(io.StringIO(output)):
        if len(row) != 16:
            continue
        values = [part.strip() for part in row]
        uuid, name = values[:2]
        if not uuid or not name:
            continue
        device = {
            "uuid": uuid, "name": name,
            "memory_total_mib": _optional_int(values[2]),
            "memory_used_mib": _optional_int(values[3]),
            "memory_free_mib": _optional_int(values[4]),
            "utilization_percent": _optional_int(values[5]),
            "temperature_c": _optional_int(values[6]),
            "driver_version": values[7] or None,
            "performance_state": values[8] or None,
            "fan_percent": _optional_int(values[9]),
            "power_draw_w": _optional_float(values[10]),
            "graphics_clock_mhz": _optional_int(values[11]),
            "sm_clock_mhz": _optional_int(values[12]),
            "memory_clock_mhz": _optional_int(values[13]),
            "pcie_link_generation": _optional_int(values[14]),
            "pcie_link_width": _optional_int(values[15]),
            "processes": [],
            "processes_available": False,
        }
        devices.append(device)
        by_uuid[uuid] = device

    process_ok, process_output = _run_query(
        executable, "--query-compute-apps=gpu_uuid,pid,process_name,used_memory"
    )
    if process_ok:
        for row in csv.reader(io.StringIO(process_output)):
            if len(row) != 4:
                continue
            uuid, pid, process_name, memory = [part.strip() for part in row]
            device = by_uuid.get(uuid)
            if device is None:
                continue
            device["processes"].append({
                "pid": _optional_int(pid),
                "name": process_name or None,
                "memory_used_mib": _optional_int(memory),
            })
        for device in devices:
            device["processes_available"] = True

    return {
        "available": True, "source": "nvidia-smi", "captured_at": captured_at,
        "processes_reason": None if process_ok else process_output,
        "devices": devices,
    }
