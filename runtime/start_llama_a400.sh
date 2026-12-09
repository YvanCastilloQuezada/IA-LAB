#!/usr/bin/env bash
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
