#!/bin/bash
# Usage: bash scripts/agensh_native32/submit.sh pilot|pure|mixed [afterok-job].
set -eu -o pipefail
cd "$(dirname "$0")/../.."
out=results/agensh/native32
stage=$1
opts=()
mkdir -p "$out/logs"
exec 9>>"$out/submit.lock"
flock -x 9
if [[ -s "$out/jobs.tsv" ]]; then
    prior=$(awk -v stage="$stage" '($2==stage){id=$1}END{print id}' "$out/jobs.tsv")
    if [[ -n "$prior" ]]; then
        active=$(squeue --noheader --jobs="$prior" -o '%T' 2>/dev/null || true)
        if [[ -n "$active" ]]; then echo "$prior"; exit 0; fi
    fi
fi
if [[ "$stage" == pilot ]]; then
    mode=pilot; tmax=45; tmin=8; ids=0
else
    case "$stage" in pure|mixed) ;; *) exit 2 ;; esac
    mode=main
    [[ -s "$out/freeze.json" ]]
    vals=$(python3 scripts/agensh_native32/budget.py "$stage")
    read -r tmin tmax <<< "$vals"
    ids=$(python3 scripts/agensh_native32/work.py pending "$stage")
    if [[ -z "$ids" ]]; then exit 0; fi
    if [[ "$stage" == mixed && -z "${2:-}" ]]; then
        [[ -z "$(python3 scripts/agensh_native32/work.py pending pure)" ]]
    fi
    opts+=(--array="$ids%6")
fi
if [[ -n "${2:-}" ]];then
   [[ "$2" =~ ^[0-9]+$ ]]
   opts+=(--dependency="afterok:$2" --kill-on-invalid-dep=yes)
fi
id=$(sbatch --parsable "${opts[@]}" --job-name="nat32-$stage" --time="$tmax" --time-min="$tmin" --chdir="$PWD" \
     --output="$out/logs/slurm-%A-%a.out" scripts/agensh_native32/worker.sh "$mode")
id="${id%%;*}"
printf '%s\t%s\t%s\t%s\n' "$id" "$stage" "$ids" "${2:-none}" >> "$out/jobs.tsv"
echo "$id"
