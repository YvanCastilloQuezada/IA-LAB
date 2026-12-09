#!/usr/bin/env bash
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
