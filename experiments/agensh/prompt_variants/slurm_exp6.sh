#!/bin/bash
#SBATCH --job-name=exp6
#SBATCH --partition=neulab-mini
#SBATCH --qos=neulab_mini_qos
#SBATCH --gres=gpu:A6000:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=48G
#SBATCH --time=08:00:00
#SBATCH --output=/data/user_data/demiw/capstone_md/nb32_variants/logs/slurm/%x-%j.log
# usage: sbatch slurm_exp6.sh "<part> ..."
echo "== job $SLURM_JOB_ID on $(hostname) $(nvidia-smi --query-gpu=name --format=csv,noheader)"
/data/user_data/demiw/capstone_md/nb32_wt/experiments/agensh/prompt_variants/run_exp6.sh "$1" --port $((40000 + SLURM_JOB_ID % 20000))
