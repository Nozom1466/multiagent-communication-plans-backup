#!/bin/bash
#SBATCH --job-name=exp5
#SBATCH --partition=neulab-mini
#SBATCH --qos=neulab_mini_qos
#SBATCH --gres=gpu:A6000:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=48G
#SBATCH --time=08:00:00
#SBATCH --output=/data/user_data/demiw/capstone_md/nb32_variants/logs/slurm/%x-%j.log
# usage: sbatch slurm_exp5.sh "<schedule> ..."   (second A6000; finished cases are skipped on resubmission)
echo "== job $SLURM_JOB_ID on $(hostname) $(nvidia-smi --query-gpu=name --format=csv,noheader)"
/data/user_data/demiw/capstone_md/nb32_wt/experiments/agensh/prompt_variants/run_exp5.sh "$1" --port $((40000 + SLURM_JOB_ID % 20000))
