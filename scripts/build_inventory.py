#!/usr/bin/env python3
"""IA-LAB - Generador de inventario de modelos y scripts de runtime (F3 + F4)."""
from pathlib import Path
import hashlib
import json
import os

print("=" * 60)
print("F3: INVENTARIO DE MODELOS")
print("=" * 60)

models_dir = Path("/home/arki/ARE-AI-MODEL-LAB-C5.1-GIT/models")
inventory_dir = Path("inventory")
inventory_dir.mkdir(exist_ok=True)

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024*1024), b""):
            h.update(chunk)
    return h.hexdigest()

models = []
if models_dir.exists():
    for f in sorted(models_dir.glob("*.gguf")):
        size_mb = f.stat().st_size / (1024 * 1024)
        print(f"  Calculando hash de {f.name} ({size_mb:.0f} MB)...")
        digest = sha256_file(f)
        models.append({
            "name": f.name,
            "path": str(f),
            "size_bytes": f.stat().st_size,
            "size_mb": round(size_mb, 1),
            "sha256": digest,
        })
else:
    print(f"  WARNING: Directorio no encontrado: {models_dir}")

inventory = {
    "schema": "IA-LAB-MODEL-INVENTORY-1.0",
    "generated_at": "2026-12-09T00:00:00Z",
    "models_dir": str(models_dir),
    "models": models,
    "total_models": len(models),
}

inventory_path = inventory_dir / "models.json"
inventory_path.write_text(json.dumps(inventory, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"  OK Inventario guardado: {inventory_path}")
print(f"  Total modelos: {len(models)}")

print()
print("=" * 60)
print("F4: SCRIPTS DE ARRANQUE")
print("=" * 60)

runtime_dir = Path("runtime")
runtime_dir.mkdir(exist_ok=True)

script_3060 = """#!/usr/bin/env bash
# IA-LAB Runtime - RTX 3060 (puerto 11800)
LAB="/home/arki/ARE-AI-MODEL-LAB-C5.1-GIT"
MODEL="$LAB/models/gemma-4-12B-coder-fable5-composer2.5-IQ4_XS.gguf"
DRAFT="$LAB/models/mtp-gemma-4-12B-it.gguf"
LLAMA_BIN="/home/arki/ARE-AI-MODEL-LAB/runtime/llama.cpp-b12971/llama-b12971/llama-server"
LOG="/tmp/ia-lab-3060.log"
if [ ! -f "$MODEL" ]; then echo "ERROR: Modelo no encontrado: $MODEL"; exit 1; fi
echo "Arrancando RTX 3060 (puerto 11800)..."
nohup "$LLAMA_BIN" --model "$MODEL" --model-draft "$DRAFT" --spec-type draft-mtp --spec-draft-n-max 3 --spec-draft-p-min 0.75 --host 127.0.0.1 --port 11800 --ctx-size 36864 --n-gpu-layers 99 --flash-attn on --cache-type-k q8_0 --cache-type-v q8_0 --temp 0.0 --top-p 0.95 --top-k 64 --reasoning off --verbosity 3 > "$LOG" 2>&1 &
echo "PID: $!"
echo "Log: $LOG"
sleep 40
if curl -fsS http://127.0.0.1:11800/health >/dev/null 2>&1; then
  echo "OK Servidor en http://127.0.0.1:11800"
  curl -fsS http://127.0.0.1:11800/health
  echo
else
  echo "ERROR Servidor NO responde. Log:"
  tail -20 "$LOG"
fi
"""

script_a400 = """#!/usr/bin/env bash
# IA-LAB Runtime - RTX A400 (puerto 11801)
LAB="/home/arki/ARE-AI-MODEL-LAB-C5.1-GIT"
MODEL="$LAB/models/gemma-4-E2B-it-S-TS-Q4_K_S.gguf"
DRAFT="$LAB/models/mtp-gemma-4-E2B-it.gguf"
LLAMA_BIN="/home/arki/ARE-AI-MODEL-LAB/runtime/llama.cpp-b12971/llama-b12971/llama-server"
LOG="/tmp/ia-lab-a400.log"
if [ ! -f "$MODEL" ]; then echo "ERROR: Modelo no encontrado: $MODEL"; exit 1; fi
echo "Arrancando RTX A400 (puerto 11801)..."
nohup "$LLAMA_BIN" --model "$MODEL" --model-draft "$DRAFT" --spec-type draft-mtp --spec-draft-n-max 6 --spec-draft-p-min 0.7 --host 127.0.0.1 --port 11801 --ctx-size 65536 --n-gpu-layers 99 --flash-attn on --fit off --temp 0.0 --top-p 0.95 --top-k 64 --jinja > "$LOG" 2>&1 &
echo "PID: $!"
echo "Log: $LOG"
sleep 40
if curl -fsS http://127.0.0.1:11801/health >/dev/null 2>&1; then
  echo "OK Servidor en http://127.0.0.1:11801"
  curl -fsS http://127.0.0.1:11801/health
  echo
else
  echo "ERROR Servidor NO responde. Log:"
  tail -20 "$LOG"
fi
"""

(runtime_dir / "start_llama_3060.sh").write_text(script_3060, encoding="utf-8")
(runtime_dir / "start_llama_a400.sh").write_text(script_a400, encoding="utf-8")
os.chmod(runtime_dir / "start_llama_3060.sh", 0o755)
os.chmod(runtime_dir / "start_llama_a400.sh", 0o755)
print("  OK runtime/start_llama_3060.sh")
print("  OK runtime/start_llama_a400.sh")

readme = """# Inventory - Model Lab
Este directorio contiene el inventario verificable de modelos disponibles en IA-LAB.
## Archivo: models.json
Generado por scripts/build_inventory.py. Contiene:
- name: nombre del archivo .gguf
- path: ruta absoluta en disco
- size_bytes / size_mb: tamano del archivo
- sha256: hash criptografico (para verificar integridad)
## Regenerar el inventario
python3 scripts/build_inventory.py
## Politica de integridad
Ningun modelo se considera valido para evaluacion si su sha256 no coincide con el registrado aqui.
"""
(inventory_dir / "README.md").write_text(readme, encoding="utf-8")
print("  OK inventory/README.md")

print()
print("=" * 60)
print("F3 + F4 COMPLETADAS")
print("=" * 60)
print(f"  Modelos inventariados: {len(models)}")
for m in models:
    print(f"    - {m['name']} ({m['size_mb']} MB)")
print("  Scripts de arranque:")
print("    - runtime/start_llama_3060.sh")
print("    - runtime/start_llama_a400.sh")
