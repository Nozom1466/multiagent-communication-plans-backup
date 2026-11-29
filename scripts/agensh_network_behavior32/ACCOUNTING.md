# Study resource accounting

`accounting.py` is read-only. It discovers job IDs only from successful
`network_behavior32` submission records (calibration, each main version's pilot
and formal arrays, native smoke, preflight, dedicated study controllers and analysis workers). Dedicated support jobs are discovered from `main-*/controller/submission*.json` and `main-*/analysis/submissions/*.json`, with their exact study job names checked. Controller replacements remain separate allocations. It does not query the user's entire
queue or count neighboring experiments. `--include-current-controller` additionally
registers the current `capstone-codex` allocation from a small, nonsensitive Slurm
environment proof and keeps it separate because this shared allocation predates
the study. No jobs are submitted or modified.

Run:

```bash
python scripts/agensh_network_behavior32/accounting.py \
  --include-current-controller --scan-trace-usage
```

Each invocation writes a new timestamped directory under
`results/agensh/network_behavior32/accounting/`, outside frozen experiment roots.
The optional trace scan may be omitted for quick scheduler updates. It reads each
attempt's current JSONL prefix, including incomplete/aborted attempts, and retains
prefix sizes/hashes. An unfinished trailing line is identified, not silently
interpreted as a model response. Reported tokens come from actual response usage;
missing and outstanding/cancelled generations remain explicitly incomplete.

The exact scheduler command, UTC start/end of the query, raw output, submission
source hashes, per-allocation ledger, per-version/mode and GPU-type totals,
request ceilings, and startup intervals are retained. The command always uses
**`sacct -D --allocations --array`**. The `-D` flag is essential: requeued jobs can
have distinct allocation records with the same JobID, and ordinary `sacct` hides
older records. DBIndex identifies separate database records. Steps are excluded
so batch/extern records do not double-count their parent allocation.

GPU allocation seconds are `ElapsedRaw × AllocTRES GPU count`. `gres/gpu=4` and
`gres/gpu:l40s=4` are aliases for the same four GPUs; they are counted once. TRES
counts already cover all allocated nodes and are not multiplied by node count.
CPU allocation seconds similarly multiply elapsed time by allocated CPUs.
Pending/cancelled-before-start records consume zero allocation seconds.
Running allocations are partial snapshots, while each ended requeue allocation
retains its already spent cost. `REQUEUED` does not identify its underlying cause.

These are **allocation hours**, not measured GPU utilization, kernel time or
active CPU computation. Allocation-only `sacct` reports utilization fields as
zero without step data; zero `TotalCPU` must not be read as measured idle time.
The reported CPU/GPU request ceilings are per submitted task and single attempt,
not promised reservations or lifetime ceilings after requeue. These distinctions
follow the [official Slurm accounting documentation](https://slurm.schedmd.com/sacct.html).

`startup_intervals.csv` matches each execution/ready marker to the specific
allocation using job identity and timestamps. Allocation-to-ready includes native
services, model loading, compilation and warmup/probes. It is not isolated model
warmup time. Repeated starts and startup time in requeued allocations are reported
without declaring all that work wasted: partial traces can still be informative.
Failure/cancellation costs are retained regardless of scientific success.

`attempt_model_usage.csv` reports actual response token totals, requests,
responses, cancellations, outstanding requests and summed client wait time for
all observed attempts. Concurrent requests overlap, so their summed waits are
**not** episode wall time or GPU hours. Existing accepted analysis features also
provide reported prompt/completion tokens, partial-token flags and actual
`endpoint_ms` (episode elapsed wall time), plus first-delivery time and target
state-duration bounds. Shared-serving GPU hours stay at allocation level; no
unsupported per-agent GPU cost is manufactured.

The shared interactive controller's CPU allocation hours remain separate from study-job CPU totals. Dedicated experiment controllers and analysis workers are included in study totals, with their own mode labels.
Interactive checkpoint verification, implementation, analysis and report writing
share that controller and have no exclusive per-task CPU accounting. Its full
allocation is contextual overhead, not a claim that every hour belongs to this
study. External assistant/API compute is not visible to local Slurm accounting.

Eleven CPU tests cover the historical **404 GPU-second** v1 pilot case (64+123
seconds from requeued allocations and 217 seconds from a cancelled allocation),
GPU alias/node handling, duplicate/foreign-job rejection, pending/live separation,
explicit-submission inventory, array throttles, timezone conversion, incomplete
trace tokens, allocation-specific startup matching, dedicated support jobs and their replacements.
