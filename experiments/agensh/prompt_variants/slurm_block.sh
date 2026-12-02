#!/bin/bash
#SBATCH --job-name=nb32
#SBATCH --partition=preempt
#SBATCH --qos=preempt_qos
#SBATCH --requeue
#SBATCH --gres=gpu:L40S:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=48G
#SBATCH --time=06:00:00
#SBATCH --output=/data/user_data/demiw/capstone_md/nb32_variants/logs/slurm/%x-%j.log
# One Slurm job = one GPU, its own vLLM server and services, a list of cases run in sequence.
# usage: sbatch [-J name] slurm_block.sh <run_cases.py arguments...>
# The GPU type is pinned (L40S, the study's type) because per-step latency decides the last-write race;
# arms that are compared must run on the same GPU type.
B=/data/user_data/demiw/capstone_md
cd $B/nb32_wt/experiments/agensh/prompt_variants
echo "== $(date +%F_%T) job $SLURM_JOB_ID on $(hostname) $(nvidia-smi --query-gpu=name --format=csv,noheader) :: $*"
$B/tools/runtime/board-env/bin/python run_cases.py --gpu-fraction 0.65 --port $((40000 + SLURM_JOB_ID % 20000)) "$@" 2>&1 | cut -c1-400
echo "JOB_DONE $(date +%F_%T) exit=${PIPESTATUS[0]}"
