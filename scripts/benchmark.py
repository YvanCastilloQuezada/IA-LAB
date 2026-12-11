#!/usr/bin/env python3
"""IA-LAB F7: benchmark reproducible de endpoints OpenAI-compatible y GPU."""

import argparse
import json
import subprocess
import time
import urllib.request
import urllib.error
import hashlib
import os
from pathlib import Path
from datetime import datetime, timezone


ROOT = Path(__file__).resolve().parents[1]


def atomic_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    temp.replace(path)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def gpu_snapshot():
    command = [
        "nvidia-smi",
        "--query-gpu=index,uuid,name,memory.total,memory.used,memory.free,utilization.gpu",
        "--format=csv,noheader,nounits",
    ]
    try:
        p = subprocess.run(command, capture_output=True, text=True, timeout=10)
        if p.returncode != 0:
            return {"available": False, "error": p.stderr.strip()}

        devices = []
        for line in p.stdout.splitlines():
            parts = [x.strip() for x in line.split(",")]
            if len(parts) != 7:
                continue
            devices.append({
                "index": int(parts[0]),
                "uuid": parts[1],
                "name": parts[2],
                "memory_total_mb": int(parts[3]),
                "memory_used_mb": int(parts[4]),
                "memory_free_mb": int(parts[5]),
                "utilization_percent": int(parts[6]),
            })
        return {"available": True, "devices": devices}
    except (FileNotFoundError, subprocess.TimeoutExpired, ValueError) as exc:
        return {"available": False, "error": str(exc)}


def http_json(url, payload=None, timeout=30):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as response:
        raw = response.read()
        return json.loads(raw.decode("utf-8"))


def discover_model(base_url):
    data = http_json(base_url.rstrip("/") + "/models", timeout=15)
    models = data.get("data", [])
    if not models:
        raise RuntimeError("El endpoint /models no devolvió modelos.")
    return models[0].get("id"), models


def benchmark(base_url, model, prompt, max_tokens, timeout):
    base_url = base_url.rstrip("/")
    discovered = None

    if not model:
        model, discovered = discover_model(base_url)

    before = gpu_snapshot()
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0,
        "max_tokens": max_tokens,
        "stream": False,
    }

    started = time.monotonic()
    response = http_json(
        base_url + "/chat/completions",
        payload=payload,
        timeout=timeout,
    )
    elapsed = time.monotonic() - started
    after = gpu_snapshot()

    choices = response.get("choices") or []
    if not choices:
        raise RuntimeError("Respuesta sin choices: formato no compatible.")

    message = choices[0].get("message") or {}
    usage = response.get("usage") or {}
    completion_tokens = usage.get("completion_tokens")
    prompt_tokens = usage.get("prompt_tokens")

    if not isinstance(completion_tokens, int) or completion_tokens <= 0:
        raise RuntimeError(
            "El servidor no informó completion_tokens válidos; "
            "no se calculará tokens/s inventando el dato."
        )

    return {
        "status": "PASS",
        "endpoint": base_url,
        "model_requested": model,
        "model_discovery": discovered,
        "prompt": prompt,
        "max_tokens_requested": max_tokens,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": usage.get("total_tokens"),
        "elapsed_seconds": round(elapsed, 4),
        "completion_tokens_per_second": round(completion_tokens / elapsed, 3)
            if elapsed > 0 else None,
        "response": message.get("content", ""),
        "gpu_before": before,
        "gpu_after": after,
        "server_fingerprint": response.get("system_fingerprint"),
    }


def main():
    parser = argparse.ArgumentParser(description="IA-LAB F7 benchmark")
    parser.add_argument(
        "--endpoint",
        default=os.environ.get("IA_LAB_API_BASE", "http://127.0.0.1:11800/v1"),
    )
    parser.add_argument("--model", default=os.environ.get("IA_LAB_MODEL"))
    parser.add_argument("--prompt", default="Responde brevemente: ¿cuánto es 12 por 12?")
    parser.add_argument("--max-tokens", type=int, default=64)
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument(
        "--output",
        default=str(ROOT / "benchmarks" / "benchmark-latest.json"),
    )
    args = parser.parse_args()

    if args.max_tokens < 1 or args.timeout < 1:
        parser.error("--max-tokens y --timeout deben ser positivos.")

    report = {
        "schema": "IA-LAB-BENCHMARK-1.1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": "FAIL",
        "benchmark": None,
        "error": None,
    }

    try:
        report["benchmark"] = benchmark(
            args.endpoint,
            args.model,
            args.prompt,
            args.max_tokens,
            args.timeout,
        )
        report["status"] = "PASS"
    except Exception as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"

    atomic_json(args.output, report)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    print(f"\nInforme: {args.output}")
    raise SystemExit(0 if report["status"] == "PASS" else 1)


if __name__ == "__main__":
    main()
