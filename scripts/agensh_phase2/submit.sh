#!/bin/bash
# Usage: bash scripts/agensh_phase2/submit.sh pure|mixed [afterok-array-job-ID].
set -euo pipefail
cd "$(dirname "$0")/../.."
stage="$1"
out=results/agensh/phase2
if [[ "$stage" != pure && "$stage" != mixed ]]; then exit 2; fi
mkdir -p "$out/logs"
ids=$(python3 scripts/agensh_phase2/run.py pending "$stage")
if [[ -z "$ids" ]]; then exit 0; fi
read -r minimum maximum <<< "$(python3 scripts/agensh_phase2/run.py walltime "$stage")"
options=()
if [[ -n "${2:-}" ]]; then
    [[ "$2" =~ ^[0-9]+$ ]]
    options+=(--dependency="afterok:$2" --kill-on-invalid-dep=yes)
elif [[ "$stage" == mixed ]]; then
    left=$(python3 scripts/agensh_phase2/run.py pending pure)
    if [[ -n "$left" ]]; then
        echo "Mixed stage requires completed pure stage or an explicit dependency job ID." >&2
        exit 2
    fi
fi
id=$(sbatch --parsable --array="$ids%24" --job-name="phase2-$stage" --chdir="$PWD" \
     --time="$maximum" --time-min="$minimum" \
     --output="$out/logs/%A_%a.out" "${options[@]}" scripts/agensh_phase2/worker.sh)
id="${id%%;*}"
printf '%s\t%s\t%s\t%s\n' "$id" "$stage" "$ids" "${2:-none}" >> "$out/jobs.tsv"
echo "$id"
