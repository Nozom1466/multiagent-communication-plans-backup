# Automatic accepted-trace analysis

`analyze_run.py` is outside the frozen execution source. It performs no model
inference, scientific rerun, job submission, Git write, paper publication, or goal
completion. `main_run.OUT` selects the registered `main-v2` study. Pilot and formal
cases never enter the same feature directory.

The existing `/home/tianshim/.venvs/kvpacket-paper/bin/python` environment supplies
NumPy and Matplotlib. The worker does not install packages or change the frozen
board or serving environments.

## Entry points

Run once from the repository root:

```bash
/home/tianshim/.venvs/kvpacket-paper/bin/python \
  scripts/agensh_network_behavior32/analyze_run.py \
  --once --mode both --allow-partial
```

The prepared worker supports a two-day CPU allocation. The operator, not this
script, submits it:

```bash
sbatch --job-name=nb32-main-v2-analysis --qos=brisket_qos \
  scripts/agensh_network_behavior32/analysis_worker.sh \
  --watch --mode both --allow-partial --poll-seconds 60
```

The worker requests brisket, 2 CPUs and 12 GiB, with no GPU. On its own Slurm USR1
advance signal it preserves in-progress analysis and may requeue **only its own
analysis allocation**. `ANALYSIS_SELF_REQUEUE=0` disables that self-requeue.
A science or evidence error exits with preserved diagnostics; it does not trigger
an inference retry. The shell checks the analysis process's interruption exit
code before asking Slurm to requeue.

One nonblocking flock at `OUT/analysis/.analysis.lock` prevents competing writers,
including writers using different analysis code versions. Poll intervals are at
most 60 seconds. Polling reads marker stats and changed marker bytes, never raw
trajectory contents. An unchanged marker can be reused only for the same frozen
study. Previously accepted markers that disappear or change cause a stop.

## Source and acceptance contracts

Before importing application modules, the controller captures its analysis
sources, dependencies, interpreter, and NumPy/Matplotlib versions. It copies the
source bytes into a versioned directory and binds all work to that fingerprint:

```
OUT/analysis/<analysis-source-fingerprint>/
  analysis_source.json
  source/
  state.json
  latest.json
  pilot/
  main/
```

Every stage checks that these source bytes and the frozen execution still match.
A mid-run change preserves failed/interrupted outputs and requires a fresh
controller version; old imported functions are never labeled with a new hash.
Both registered manifests remain bound even when `--mode` selects only one cohort.

A marker is only a polling hint until a batch is analyzed. For each newly seen or
metadata-changed attempt, the controller calls the runner's full acceptance
validation, checks every evidence hash, resolves the exact marker-selected
attempt, and compares both launch and outcome `caseSpec` to the derived registered
execution case. Unchanged previously validated attempts can be reused during
partial analysis only, bound to device, inode, size, nanosecond modification and
change times, DONE digest, source version, and registered case. It neither chooses
among attempts by success nor accepts an unmarked completed trace. The extractor
independently rechecks its raw/audit/DONE provenance.

## Partial and complete states

With `--allow-partial`, a batch is extracted when at least 25 new accepted cases
are available, new cases have waited 15 minutes since the previous extraction, or
the cohort has become complete. The first available batch is immediately eligible;
`--once` explicitly processes any new available batch. With no new cases,
unchanged raw files are not repeatedly rehashed. Even when new cases trigger a
partial batch, the extractor's explicit `full_verify=False` path checks the prior
raw/audit/DONE and per-case cache stamps instead of rehashing unchanged large
traces. Any metadata change returns to full content validation or fails. This is
a provisional speed optimization, not a content-integrity certificate.
Completion always triggers full validation of every accepted case and every
cached feature (`full_verify=True`), regardless of prior reuse. Without the
partial flag, only complete cohorts are processed.

Extraction calls `analysis_extract.extract_batch()` with Python paths, avoiding
command-line length limits. Each case's compressed feature cache is immutable and
provenance-bound. Only compact aggregate CSVs and their index are replaced as
accepted cases accumulate. The feature manifest explicitly records
`partial_aggregate`, `cohort_complete`, and registered/completed counts. Progress
and source-marker snapshots remain outside raw attempt folders. A failed or
interrupted run directory is preserved; completed per-case caches can be reused.

An incomplete formal cohort produces **features only**: no confidence intervals,
final figures, or completion certificate. At all 12,060 accepted cases, the worker
runs primary contrasts, descriptive behavior, matched policies, and secondary
own-task obstruction analyses, then calls the figure renderer with all four
bundles. It checks full coverage, output/input hashes, figure provenance and the
scientific cohort label.

At all 80 accepted pilots, the worker produces only extracted features, secondary
engineering summaries, and watermarked engineering figures. A valid pilot cohort
with no eligible nonempty plot is reported as `unsupported_gallery`; no plot is
fabricated and no outcome is dropped to make one.

A successful full pass writes `<mode>/analysis_complete.json` only after the
extractor reports `validation.full_verify=true` with zero stat-only reuse. It binds the input
DONE markers, both registration hashes, captured code, aggregate outputs,
per-case cache manifests, and all analysis/figure artifacts. Its
`scientific_analysis_complete` field is true only for main; pilot uses
`engineering_analysis_complete`. Resuming a certified version verifies its output
hashes and per-case caches once before reusing it. Repeated watch polls do not
rehash the completed feature corpus. This certificate means analysis completed;
authored findings, final paper/report review, and the user's goal remain separate.

`test_analyze_run.py` covers exact case acceptance, marker/raw/source mutation,
partial-only processing, count/time throttling, changed evidence including a
same-length edit with restored modification time, mandatory final full-content
validation, pilot/formal separation, complete
resume, cancellation preservation, all-four-bundle wiring, empty engineering
galleries, and output provenance. Its controlled fixtures are never research data.
