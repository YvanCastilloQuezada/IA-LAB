#!/usr/bin/env bash
# IA-LAB F9: benchmark -> evaluación externa opcional -> certificación.
# No contiene rutas a repositorios fuente ni oculta errores.

ROOT="/home/arki/AI-LAB"
PYTHON="${PYTHON:-python3}"

API_BASE="${IA_LAB_API_BASE:-http://127.0.0.1:11800/v1}"
MODEL="${IA_LAB_MODEL:-}"
INVENTORY="${IA_LAB_INVENTORY:-$ROOT/inventory/models.json}"
BATTERY="${IA_LAB_BATTERY:-$ROOT/datasets/ARE-EVALUACION-02-115-PREGUNTAS.json}"
RESULTS="${IA_LAB_RESULTS:-}"
EVAL_COMMAND_FILE="${IA_LAB_EVAL_COMMAND_FILE:-}"

BENCHMARK="$ROOT/benchmarks/benchmark-latest.json"
CERT_DIR="$ROOT/evaluation/certificates"
LOG_DIR="$ROOT/logs"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
LOG="$LOG_DIR/orchestration-$TIMESTAMP.log"

mkdir -p "$LOG_DIR" "$ROOT/benchmarks" "$CERT_DIR"

log() {
    printf '%s\n' "$*" | tee -a "$LOG"
}

fail() {
    log "ORCHESTRATION_FAILED: $*"
    log "Log: $LOG"
    exit 1
}

log "============================================================"
log "IA-LAB F9 — FULL EVALUATION"
log "============================================================"
log "Root: $ROOT"
log "Endpoint: $API_BASE"
log "Model: ${MODEL:-AUTO_DISCOVERY}"
log "Battery: $BATTERY"
log "Results: ${RESULTS:-NOT_CONFIGURED}"
log "Log: $LOG"

[ -d "$ROOT" ] || fail "No existe la raíz IA-LAB."
[ -f "$ROOT/scripts/benchmark.py" ] || fail "No existe F7 benchmark.py."
[ -f "$ROOT/evaluation/certification.py" ] || fail "No existe F8 certification.py."
[ -f "$INVENTORY" ] || fail "No existe el inventario: $INVENTORY."
[ -f "$BATTERY" ] || fail "No existe la batería: $BATTERY."

log ""
log "[1/3] Ejecutando benchmark F7..."
BENCH_ARGS=(--endpoint "$API_BASE" --output "$BENCHMARK")
if [ -n "$MODEL" ]; then
    BENCH_ARGS+=(--model "$MODEL")
fi

"$PYTHON" "$ROOT/scripts/benchmark.py" "${BENCH_ARGS[@]}" >> "$LOG" 2>&1
STATUS=$?
[ "$STATUS" -eq 0 ] || fail "F7 falló. Revisar el log."
log "F7: PASS"

log ""
log "[2/3] Evaluación..."
if [ -n "$EVAL_COMMAND_FILE" ]; then
    [ -x "$EVAL_COMMAND_FILE" ] || fail "El comando de evaluación no existe o no es ejecutable: $EVAL_COMMAND_FILE"
    "$EVAL_COMMAND_FILE" >> "$LOG" 2>&1
    STATUS=$?
    [ "$STATUS" -eq 0 ] || fail "El comando de evaluación terminó con error."
    log "Evaluación externa: PASS"
else
    log "No se lanzó una evaluación nueva."
    log "Se utilizarán resultados existentes únicamente si IA_LAB_RESULTS apunta a evidencia válida."
fi

[ -n "$RESULTS" ] || fail "Falta IA_LAB_RESULTS. Indica el archivo o directorio real de resultados."
[ -e "$RESULTS" ] || fail "No existe la evidencia de resultados: $RESULTS"

if [ -z "$MODEL" ]; then
    MODEL="$("$PYTHON" -c 'import json,sys; d=json.load(open(sys.argv[1])); print((d.get("benchmark") or {}).get("model_requested",""))' "$BENCHMARK")"
fi
[ -n "$MODEL" ] || fail "No se pudo identificar el modelo del benchmark."

log ""
log "[3/3] Certificación F8..."
"$PYTHON" "$ROOT/evaluation/certification.py" \
    --model "$MODEL" \
    --inventory "$INVENTORY" \
    --battery "$BATTERY" \
    --results "$RESULTS" \
    --benchmark "$BENCHMARK" \
    --output-dir "$CERT_DIR" >> "$LOG" 2>&1
STATUS=$?
[ "$STATUS" -eq 0 ] || fail "F8 rechazó la evidencia."

log ""
log "============================================================"
log "ORCHESTRATION_PASS"
log "Benchmark: $BENCHMARK"
log "Certificate manifests: $CERT_DIR"
log "Log: $LOG"
log "============================================================"
