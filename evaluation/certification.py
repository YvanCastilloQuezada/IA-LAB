#!/usr/bin/env python3
"""IA-LAB F8: manifiesto de certificación basado en evidencias verificables.

Este mecanismo genera un manifiesto con hashes SHA-256.
No constituye una firma digital ni acredita calidad del modelo.
"""

import argparse
import hashlib
import json
import re
from pathlib import Path
from datetime import datetime, timezone


ROOT = Path(__file__).resolve().parents[1]


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def evidence_hash(path):
    path = Path(path).resolve()
    if not path.exists():
        raise FileNotFoundError(f"No existe la evidencia: {path}")

    if path.is_file():
        return {
            "type": "file",
            "sha256": sha256_file(path),
            "size_bytes": path.stat().st_size,
            "files": 1,
        }

    entries = []
    for item in sorted(p for p in path.rglob("*") if p.is_file()):
        if item.is_symlink():
            raise ValueError(f"No se certifican enlaces simbólicos: {item}")
        relative = item.relative_to(path).as_posix()
        entries.append({
            "path": relative,
            "size_bytes": item.stat().st_size,
            "sha256": sha256_file(item),
        })

    if not entries:
        raise ValueError(f"El directorio de resultados está vacío: {path}")

    canonical = json.dumps(
        entries, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")

    return {
        "type": "directory",
        "sha256": hashlib.sha256(canonical).hexdigest(),
        "files": len(entries),
        "entries": entries,
    }


def load_inventory(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    models = data.get("models")
    if not isinstance(models, list):
        raise ValueError("El inventario debe contener una lista 'models'.")
    return data, models


def certify(model_name, inventory_path, battery_path, results_path,
            benchmark_path, output_dir):
    inventory_path = Path(inventory_path).resolve()
    battery_path = Path(battery_path).resolve()
    results_path = Path(results_path).resolve()
    benchmark_path = Path(benchmark_path).resolve()

    inventory, models = load_inventory(inventory_path)
    matches = [m for m in models if m.get("name") == model_name]

    if len(matches) != 1:
        raise ValueError(
            f"Se esperaba exactamente un modelo '{model_name}' en inventory; "
            f"encontrados: {len(matches)}."
        )

    model = matches[0]
    model_hash = str(model.get("sha256", "")).lower()
    if not re.fullmatch(r"[0-9a-f]{64}", model_hash):
        raise ValueError("El modelo no tiene un SHA-256 válido en el inventario.")

    benchmark = json.loads(benchmark_path.read_text(encoding="utf-8"))
    if benchmark.get("status") != "PASS":
        raise ValueError("El benchmark no tiene status PASS.")
    benchmark_model = (benchmark.get("benchmark") or {}).get("model_requested")
    if benchmark_model != model_name:
        raise ValueError(
            "El modelo del benchmark no coincide con el modelo solicitado "
            f"({benchmark_model!r} != {model_name!r})."
        )

    evidence = {
        "inventory": {
            "path": str(inventory_path),
            "sha256": sha256_file(inventory_path),
        },
        "battery": {
            "path": str(battery_path),
            **evidence_hash(battery_path),
        },
        "results": {
            "path": str(results_path),
            **evidence_hash(results_path),
        },
        "benchmark": {
            "path": str(benchmark_path),
            "sha256": sha256_file(benchmark_path),
        },
    }

    manifest = {
        "schema": "IA-LAB-CERTIFICATE-MANIFEST-1.0",
        "issued_at": datetime.now(timezone.utc).isoformat(),
        "status": "EVIDENCE_INTEGRITY_VERIFIED",
        "certification_type": "HASH_MANIFEST_NOT_DIGITAL_SIGNATURE",
        "model": {
            "name": model_name,
            "sha256": model_hash,
            "inventory_entry": model,
        },
        "evidence": evidence,
        "limitations": [
            "Verifica integridad de archivos, no calidad ni capacidad del modelo.",
            "No es una firma digital: no usa clave privada.",
            "No acredita que la evaluación sea metodológicamente válida.",
            "La identidad del archivo de pesos se toma del inventario; "
            "este script no localiza ni vuelve a hashear los pesos.",
        ],
    }

    canonical = json.dumps(
        manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    manifest["manifest_sha256"] = hashlib.sha256(canonical).hexdigest()

    output_dir = Path(output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", model_name)
    destination = output_dir / f"{safe_name}.manifest.json"
    temporary = destination.with_suffix(".json.tmp")
    temporary.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    temporary.replace(destination)

    return destination, manifest["manifest_sha256"]


def main():
    parser = argparse.ArgumentParser(description="IA-LAB F8 certification manifest")
    parser.add_argument("--model", required=True)
    parser.add_argument("--inventory", required=True)
    parser.add_argument("--battery", required=True)
    parser.add_argument("--results", required=True)
    parser.add_argument("--benchmark", required=True)
    parser.add_argument(
        "--output-dir",
        default=str(ROOT / "evaluation" / "certificates"),
    )
    args = parser.parse_args()

    try:
        path, digest = certify(
            args.model,
            args.inventory,
            args.battery,
            args.results,
            args.benchmark,
            args.output_dir,
        )
    except Exception as exc:
        print(f"CERTIFICATION_FAILED: {type(exc).__name__}: {exc}")
        raise SystemExit(1)

    print("CERTIFICATION_PASS")
    print(f"Manifest: {path}")
    print(f"SHA-256: {digest}")


if __name__ == "__main__":
    main()
