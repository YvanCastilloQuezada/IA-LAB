#!/usr/bin/env python3
"""IA-LAB - Certificador de modelos (F8)."""
import hashlib
import json
from pathlib import Path
from datetime import datetime, timezone

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024*1024), b""):
            h.update(chunk)
    return h.hexdigest()

def certify_model(model_name, inventory_path, battery_path, results_path):
    """Emite un certificado firmado con SHA-256 de la cadena de evidencia."""
    inventory = json.loads(Path(inventory_path).read_text(encoding="utf-8"))
    model_entry = next((m for m in inventory["models"] if m["name"] == model_name), None)
    if not model_entry:
        raise ValueError(f"Modelo no encontrado en inventario: {model_name}")

    battery_hash = sha256_file(battery_path) if Path(battery_path).exists() else None
    results_hash = sha256_file(results_path) if Path(results_path).exists() else None

    certificate = {
        "schema": "IA-LAB-CERTIFICATE-1.0",
        "issued_at": datetime.now(timezone.utc).isoformat(),
        "model": {
            "name": model_entry["name"],
            "sha256": model_entry["sha256"],
            "size_mb": model_entry["size_mb"],
        },
        "evidence": {
            "inventory_sha256": sha256_file(inventory_path),
            "battery_sha256": battery_hash,
            "results_sha256": results_hash,
        },
        "status": "CERTIFIED_FOR_EVALUATION",
        "limitations": [
            "Certification is for experimental evaluation only.",
            "Not for production deployment without further review.",
            "Hash chain must be verified before consumption.",
        ],
    }

    cert_hash = hashlib.sha256(
        json.dumps(certificate, sort_keys=True).encode("utf-8")
    ).hexdigest()
    certificate["certificate_sha256"] = cert_hash

    cert_path = Path(f"evaluation/certificates/{model_name}.certificate.json")
    cert_path.parent.mkdir(parents=True, exist_ok=True)
    cert_path.write_text(json.dumps(certificate, indent=2, ensure_ascii=False), encoding="utf-8")
    return str(cert_path), cert_hash

if __name__ == "__main__":
    import sys
    if len(sys.argv) < 5:
        print("Uso: python3 evaluation/certification.py <model_name> <inventory> <battery> <results>")
        sys.exit(1)
    path, h = certify_model(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4])
    print(f"Certificado emitido: {path}")
    print(f"SHA-256: {h}")
