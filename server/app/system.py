from __future__ import annotations

import csv
import io
import re
from pathlib import Path
import shutil
import subprocess
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit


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



def runtime_listener_pids(base_url: str) -> tuple[list[int] | None, str | None]:
    """Return local TCP listener PIDs; None means the observation is unavailable."""
    parsed = urlsplit(base_url)
    host = (parsed.hostname or "").lower()
    if host not in {"localhost", "127.0.0.1", "::1"}:
        return None, "runtime remoto: el PID no es observable desde este host"
    if parsed.port is None:
        return None, "URL de runtime sin puerto explícito"
    executable = shutil.which("ss")
    if not executable:
        return None, "ss no está disponible para identificar el proceso listener"
    try:
        result = subprocess.run(
            [executable, "-ltnp"], capture_output=True, text=True,
            timeout=3, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, str(exc)
    if result.returncode != 0:
        return None, result.stderr.strip() or "No se pudo consultar ss"
    pids: set[int] = set()
    socket_found = False
    for line in result.stdout.splitlines():
        columns = line.split()
        if len(columns) < 5 or not columns[3].endswith(f":{parsed.port}"):
            continue
        socket_found = True
        pids.update(int(value) for value in re.findall(r"pid=(\d+)", line))
    if socket_found and not pids:
        return None, "listener_pid_unavailable: ss ve el socket, pero no expone el PID (permisos o proceso externo)"
    if not socket_found:
        return [], None
    return sorted(pids), None



def runtime_process_tree(
    listener_pids: list[int] | None, proc_root: str | Path = "/proc",
) -> dict[str, Any]:
    """Inspect listener processes and descendants; report incomplete traversal explicitly."""
    if listener_pids is None:
        return {
            "available": False, "inspection_complete": False, "pids": [],
            "processes": [], "unreadable_pids": [], "reason": "listener PID no observable",
            "truncated": False,
        }
    root = Path(proc_root)
    discovered: dict[int, dict[str, Any]] = {}
    pending = [(pid, None) for pid in listener_pids]
    visited: set[int] = set()
    unreadable_pids: list[int] = []
    inspection_complete = True

    while pending and len(visited) < 256:
        pid, parent_pid = pending.pop(0)
        if pid in visited or pid <= 0:
            continue
        visited.add(pid)
        process_dir = root / str(pid)
        try:
            # A process directory that vanished or cannot be read is not evidence.
            process_dir.stat()
        except OSError:
            unreadable_pids.append(pid)
            inspection_complete = False
            continue

        try:
            exe = str((process_dir / "exe").resolve(strict=True))
        except (OSError, RuntimeError):
            exe = None
        try:
            raw_cmdline = (process_dir / "cmdline").read_bytes()
            argv0 = raw_cmdline.split(b"\x00", 1)[0].decode(errors="replace").strip() or None
        except OSError:
            argv0 = None

        # Linux /proc/<pid>/stat field 22 is the process start time in clock ticks.
        # It is retained as evidence to help distinguish PID reuse across observations.
        start_time_ticks = None
        try:
            stat_text = (process_dir / "stat").read_text()
            stat_tail = stat_text[stat_text.rfind(")") + 2:].split()
            if len(stat_tail) > 19:
                start_time_ticks = int(stat_tail[19])
        except (OSError, ValueError, IndexError):
            pass

        executable_name = Path(exe).name if exe else None
        process_name = executable_name or (Path(argv0).name if argv0 else None)
        children: set[int] = set()
        try:
            task_root = process_dir / "task"
            task_dirs = list(task_root.iterdir())
            if not task_dirs:
                inspection_complete = False
            for task_dir in task_dirs:
                try:
                    children_text = (task_dir / "children").read_text()
                    children.update(int(value) for value in children_text.split() if value.isdigit())
                except (OSError, ValueError):
                    inspection_complete = False
        except OSError:
            inspection_complete = False

        discovered[pid] = {
            "pid": pid,
            "parent_pid": parent_pid,
            "descendant_observed": parent_pid is not None,
            "executable_name": executable_name, "process_name": process_name,
            "identity_available": start_time_ticks is not None,
            "start_time_ticks": start_time_ticks,
        }
        pending.extend((child, pid) for child in children if child not in visited)

    truncated = bool(pending)
    if truncated:
        inspection_complete = False
    processes = [discovered[pid] for pid in sorted(discovered)]
    return {
        "available": bool(processes),
        "inspection_complete": inspection_complete and not unreadable_pids,
        "pids": sorted(discovered),
        "processes": processes,
        "unreadable_pids": sorted(set(unreadable_pids)),
        "reason": None if processes else "No se pudo leer evidencia de procesos en /proc",
        "truncated": truncated,
    }



def stable_process_pids(
    before: dict[str, Any], after: dict[str, Any],
) -> list[int]:
    """Return PIDs whose Linux process start-time identity is unchanged across a snapshot."""
    def identities(evidence: dict[str, Any]) -> dict[int, int]:
        return {
            item["pid"]: item["start_time_ticks"]
            for item in evidence.get("processes", [])
            if isinstance(item.get("pid"), int)
            and isinstance(item.get("start_time_ticks"), int)
        }

    before_ids = identities(before)
    after_ids = identities(after)
    return sorted(
        pid for pid, start_time in before_ids.items()
        if after_ids.get(pid) == start_time
    )


def process_identity_check_complete(
    before: dict[str, Any], after: dict[str, Any],
) -> bool:
    """True only when both observations contain the same fully identified PID set."""
    def identities(evidence: dict[str, Any]) -> dict[int, int] | None:
        processes = evidence.get("processes", [])
        result: dict[int, int] = {}
        for item in processes:
            pid = item.get("pid")
            start_time = item.get("start_time_ticks")
            if not isinstance(pid, int) or not isinstance(start_time, int):
                return None
            result[pid] = start_time
        return result

    before_ids = identities(before)
    after_ids = identities(after)
    return (
        before_ids is not None
        and after_ids is not None
        and before_ids == after_ids
        and before.get("inspection_complete") is True
        and after.get("inspection_complete") is True
    )


def correlate_runtime_gpu(
    runtime: Any, gpu_snapshot: dict[str, Any],
    listener_pids: list[int] | None, listener_error: str | None = None,
    process_pids: list[int] | None = None,
    process_evidence: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Correlate declared runtime GPU with process evidence from the canonical snapshot."""
    declared = runtime.gpu_uuid
    result = {
        "gpu_uuid": declared,
        "gpu_assignment_status": "unconfigured" if not declared else "declared_unverified",
        "observed_gpu_uuid": None,
        "listener_pid": None,
        "gpu_process_pid": None,
        "runtime_processes": (process_evidence or {}).get("processes", []),
        "gpu_assignment_reason": None,
        "gpu_assignment_observed_at": gpu_snapshot.get("captured_at"),
        "gpu_assignment_source": "ss+nvidia-smi PID correlation",
    }
    if not declared:
        return result
    if listener_pids is None:
        result["gpu_assignment_status"] = (
            "listener_pid_unavailable" if (listener_error or "").startswith("listener_pid_unavailable:")
            else "listener_unavailable"
        )
        result["gpu_assignment_reason"] = listener_error or "PID listener no observable"
        return result
    if not listener_pids:
        result["gpu_assignment_status"] = "listener_not_found"
        result["gpu_assignment_reason"] = "No se encontró un proceso escuchando en el puerto configurado"
        return result
    if len(listener_pids) != 1:
        result["gpu_assignment_status"] = "ambiguous_listener"
        result["gpu_assignment_reason"] = "Más de un PID aparece asociado al puerto"
        return result
    pid = listener_pids[0]
    result["listener_pid"] = pid
    if not gpu_snapshot.get("available"):
        result["gpu_assignment_status"] = "gpu_telemetry_unavailable"
        result["gpu_assignment_reason"] = gpu_snapshot.get("reason") or "Telemetría GPU no disponible"
        return result
    devices = gpu_snapshot.get("devices", [])
    if not devices:
        result["gpu_assignment_status"] = "no_gpu_devices"
        result["gpu_assignment_reason"] = "nvidia-smi respondió, pero no informó dispositivos GPU"
        return result
    if not all(device.get("processes_available") for device in devices):
        result["gpu_assignment_status"] = "process_telemetry_unavailable"
        result["gpu_assignment_reason"] = gpu_snapshot.get("processes_reason") or "Inventario de procesos GPU no disponible"
        return result
    evidence = process_evidence or {}
    if evidence.get("identity_check_performed"):
        candidate_pids = set(evidence.get("stable_pids", []))
    else:
        candidate_pids = set(process_pids or [pid])
    observed_pairs = [
        (device["uuid"], process.get("pid"))
        for device in devices
        for process in device.get("processes", [])
        if process.get("pid") in candidate_pids
    ]
    observed = sorted({gpu_uuid for gpu_uuid, _ in observed_pairs})
    if not observed:
        if (
            (evidence.get("identity_check_performed") and not evidence.get("identity_check_complete"))
            or (process_evidence is not None and not evidence.get("inspection_complete", True))
        ):
            result["gpu_assignment_status"] = "process_tree_incomplete"
            result["gpu_assignment_reason"] = (
                "No existe coincidencia con identidad de proceso estable entre las observaciones; "
                "la correlación permanece sin verificar"
            )
        else:
            result["gpu_assignment_status"] = "process_not_found"
            result["gpu_assignment_reason"] = "Ningún PID observado del runtime aparece en el inventario de procesos GPU"
        return result
    if len(observed) != 1:
        result["gpu_assignment_status"] = "ambiguous_gpu"
        result["gpu_assignment_reason"] = "El PID aparece en más de una GPU"
        return result
    result["observed_gpu_uuid"] = observed[0]
    matched_pids = sorted({process_pid for gpu_uuid, process_pid in observed_pairs if gpu_uuid == observed[0]})
    result["gpu_process_pid"] = matched_pids[0] if len(matched_pids) == 1 else None
    result["gpu_assignment_status"] = "matched" if observed[0] == declared else "mismatch"
    if observed[0] != declared:
        result["gpu_assignment_reason"] = "La GPU observada no coincide con el UUID declarado"
    return result
