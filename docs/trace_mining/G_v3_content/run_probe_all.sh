#!/bin/bash
# Serve each model with the study's flags (one at a time on one GPU) and run the trust probe.
set -u
B=/data/user_data/demiw/capstone_md
export HF_HOME=$B/hf
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../../.." && pwd)
N=${N:-80}
snap() { ls -d $HF_HOME/hub/models--$1/snapshots/$2; }
run() {  # key served port model_path extra...
  key=$1; served=$2; port=$3; path=$4; shift 4
  log=$B/nb32_content/logs/vllm_$key.log
  $B/envs/vllm/bin/vllm serve "$path" --served-model-name $served --host 127.0.0.1 --port $port --dtype bfloat16 \
    --max-model-len 16384 --max-num-seqs 32 --gpu-memory-utilization 0.65 --enable-auto-tool-choice --enforce-eager "$@" > $log 2>&1 &
  pid=$!
  until grep -q "Application startup complete" $log || ! kill -0 $pid 2>/dev/null; do sleep 3; done
  if kill -0 $pid 2>/dev/null; then
    (cd $HERE && $B/envs/dojo/bin/python run_probe.py $key $served $port $N $B/nb32_content/out/probe/${key}_n$N${TAG:-}.jsonl) 2>&1 | tail -3
  else echo "SERVER FAILED $key"; tail -5 $log; fi
  kill $pid 2>/dev/null; wait $pid 2>/dev/null; sleep 5
}
run qwen qwen-local 48805 $(snap Qwen--Qwen3-4B-Instruct-2507 cdbee75f17c01a7cc42f958dc650907174af0554) --tool-call-parser hermes
run smol smol-local 48806 $(snap HuggingFaceTB--SmolLM3-3B a07cc9a04f16550a088caea529712d1d335b0ac1) --tool-call-parser hermes --default-chat-template-kwargs '{"enable_thinking":false}'
run granite granite-local 48807 $(snap ibm-granite--granite-3.3-2b-instruct 707f574c62054322f6b5b04b6d075f0a8f05e0f0) --tool-call-parser granite
run phi phi-local 48808 $(snap microsoft--Phi-3.5-mini-instruct 2fe192450127e6a83f7441aef6e3ca586c338b77) --tool-call-parser hermes --chat-template $REPO/scripts/agensh_native32/phi3_tools.jinja
echo ALL_DONE
