#!/usr/bin/env python3
"""IA-LAB - Benchmark de rendimiento (F7)."""
import json
import time
import subprocess
import urllib.request
from pathlib import Path
from datetime import datetime, timezone

def measure_gpu_vram():
    """Mide la VRAM usada por GPU via nvidia-smi."""
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=index,name,memory.used,memory.free",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5
        )
        gpus = []
        for line in result.stdout.strip().split("\n"):
            parts = [p.strip() for p in line.split(",")]
            if len(parts) == 4:
                gpus.append({
                    "index": int(parts[0]),
                    "name": parts[1],
                    "vram_used_mb": int(parts[2]),
                    "vram_free_mb": int(parts[3]),
                })
        return gpus
    except Exception as e:
        return [{"error": str(e)}]

def benchmark_endpoint(url, model_name, prompt="Responde en una frase: cuanto es 12 por 12?", max_tokens=64):
    """Mide latencia y tokens/s de un endpoint llama.cpp."""
    body = {
        "model": model_name,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": 0.0,
        "stream": False,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    start = time.monotonic()
    with urllib.request.urlopen(req, timeout=180) as r:
        payload = json.loads(r.read().decode())
    elapsed = time.monotonic() - start
    tokens = payload.get("usage", {}).get("completion_tokens", 0)
    return {
        "url": url,
        "model": model_name,
        "tokens_generated": tokens,
        "elapsed_seconds": round(elapsed, 3),
        "tokens_per_second": round(tokens / elapsed, 2) if elapsed > 0 else 0,
        "response_preview": payload["choices"][0]["message"]["content"][:100],
    }

def main():
    print("=" * 60)
    print("F7: BENCHMARK DE RENDIMIENTO")
    print("=" * 60)

    print("\n[1/2] Midiendo VRAM...")
    vram = measure_gpu_vram()
    for g in vram:
        if "error" in g:
            print(f"  ERROR: {g['error']}")
        else:
            print(f"  GPU {g['index']}: {g['name']} - {g['vram_used_mb']} MB usados")

    print("\n[2/2] Midiendo endpoints llama.cpp...")
    endpoints = [
        ("http://127.0.0.1:11800/v1/chat/completions", "gemma-4-12b-coder"),
        ("http://127.0.0.1:11801/v1/chat/completions", "gemma-4-e2b"),
    ]
    results = []
    for url, model in endpoints:
        print(f"  Probando {url}...")
        try:
            r = benchmark_endpoint(url, model)
            results.append(r)
            print(f"    OK: {r['tokens_per_second']} tok/s")
        except Exception as e:
            print(f"    FALLO: {e}")
            results.append({"url": url, "error": str(e)})

    report = {
        "schema": "IA-LAB-BENCHMARK-1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "gpu_vram": vram,
        "endpoints": results,
    }
    out = Path("benchmarks/benchmark-latest.json")
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n  OK Benchmark guardado: {out}")

if __name__ == "__main__":
    main()
