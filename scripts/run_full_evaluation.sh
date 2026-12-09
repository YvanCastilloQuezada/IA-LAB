#!/usr/bin/env bash
# IA-LAB - Orquestador completo (F9)
set -euo pipefail

LAB="/home/arki/IA-LAB-WORK"
MODEL_DIR="/home/arki/ARE-AI-MODEL-LAB-C5.1-GIT"
BATTERY="$LAB/datasets/ARE-EVALUACION-02-115-PREGUNTAS.json"
RESULTS="$LAB/results/orchestrated-$(date -u +%Y%m%dT%H%M%SZ)"

echo "============================================================"
echo "IA-LAB ORCHESTRATOR - F9"
echo "============================================================"
echo "Bateria: $BATTERY"
echo "Resultados: $RESULTS"
echo

mkdir -p "$RESULTS"

# 1. Benchmark (F7)
echo "[1/4] Benchmark..."
cd "$LAB"
python3 scripts/benchmark.py || echo "WARN: benchmark fallo"
echo

# 2. Arrancar servidores (si no están arriba)
echo "[2/4] Verificando servidores..."
if ! curl -fsS http://127.0.0.1:11800/health >/dev/null 2>&1; then
  echo "  Arrancando 3060..."
  bash runtime/start_llama_3060.sh || echo "WARN: 3060 fallo"
fi
if ! curl -fsS http://127.0.0.1:11801/health >/dev/null 2>&1; then
  echo "  Arrancando A400..."
  bash runtime/start_llama_a400.sh || echo "WARN: A400 fallo"
fi
echo

# 3. Evaluacion (F5)
echo "[3/4] Evaluacion con Harness..."
cd "$MODEL_DIR"
if [ -f "results/ARE-EVAL-03/checkpoint-gemma-e2b.json" ]; then
  echo "  Checkpoint existente, saltando evaluacion (usar --force para relanzar)."
else
  echo "  Lanzando Harness (115 preguntas)..."
  ARE_HARNESS_CONFIG="$MODEL_DIR/config/are-eval02-c51.env" \
  PYTHONPATH=. python3 engine/are_research_harness.py eval-batch \
    --model gemma \
    --model-id "gemma-4-e2b-it" \
    --api-base "http://127.0.0.1:11801/v1" \
    --campaign-id "ARE-EVAL-03" \
    --modality "STANDARD" \
    --checkpoint-path "$MODEL_DIR/results/ARE-EVAL-03/checkpoint-gemma-e2b.json" \
    --batch-id "$(python3 -c 'import uuid; print(uuid.uuid4().hex[:8])')" \
    || echo "WARN: Harness fallo o incompleto"
fi
echo

# 4. Certificar (F8)
echo "[4/4] Certificando modelo..."
cd "$LAB"
python3 evaluation/certification.py \
  "gemma-4-E2B-it-S-TS-Q4_K_S.gguf" \
  "inventory/models.json" \
  "datasets/ARE-EVALUACION-02-115-PREGUNTAS.json" \
  "benchmarks/benchmark-latest.json" \
  || echo "WARN: certificacion fallo"
echo

echo "============================================================"
echo "ORQUESTACION COMPLETADA"
echo "Resultados en: $RESULTS"
echo "Benchmark: benchmarks/benchmark-latest.json"
echo "Certificado: evaluation/certificates/"
echo "============================================================"
