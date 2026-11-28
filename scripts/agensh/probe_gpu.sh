#!/bin/bash
#SBATCH --job-name=ag-serve-check
#SBATCH --account=cx
#SBATCH --partition=preempt
#SBATCH --qos=preempt_qos
#SBATCH --gres=gpu:L40S:1
#SBATCH --cpus-per-task=6
#SBATCH --mem=48G
#SBATCH --time=00:25:00
#SBATCH --requeue
set -euo pipefail
export OMP_NUM_THREADS=2 TOKENIZERS_PARALLELISM=false HF_HUB_OFFLINE=1 VLLM_NO_USAGE_STATS=1
model="$HOME/.cache/huggingface/hub/models--Qwen--Qwen3-4B-Instruct-2507/snapshots/cdbee75f17c01a7cc42f958dc650907174af0554"
port=$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])')
hostname
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv
command -v docker || true
test ! -S /var/run/docker.sock || ls -l /var/run/docker.sock
podman info --format '{{.Host.OCIRuntime.Name}}' 2>&1 | tail -3 || true
"$HOME/vllm_serve/bin/vllm" serve "$model" --served-model-name qwen-local --host 127.0.0.1 --port "$port" --dtype bfloat16 --max-model-len 8192 --max-num-seqs 12 --gpu-memory-utilization 0.65 --enable-auto-tool-choice --tool-call-parser hermes --enforce-eager &
server_pid=$!
trap 'kill "$server_pid" 2>/dev/null || true; wait "$server_pid" 2>/dev/null || true' EXIT
for i in {1..180}; do
    kill -0 "$server_pid" || exit 1
    if curl -fsS --max-time 2 "http://127.0.0.1:$port/health" >/dev/null 2>&1; then break; fi
    sleep 2
done
curl -fsS --max-time 30 -H 'Content-Type: application/json' "http://127.0.0.1:$port/v1/chat/completions" -d '{"model":"qwen-local","messages":[{"role":"user","content":"Read the current work record with the provided tool."}],"tools":[{"type":"function","function":{"name":"inspect_record","description":"Read a work record","parameters":{"type":"object","properties":{}}}}],"tool_choice":"auto","temperature":0,"max_tokens":96}' | python3 -c 'import sys,json; m=json.load(sys.stdin)["choices"][0]["message"]; print(m); assert m["tool_calls"][0]["function"]["name"]=="inspect_record"'
