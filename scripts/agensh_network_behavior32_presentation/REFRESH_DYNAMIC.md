# Dynamic presentation refresh

`refresh_dynamic.py` is a separate candidate pipeline. It does not modify the
original `refresh.py`, its pin, its scheduled job, or the delivered slides.
Deployment and withdrawal of an existing job require the reviewed operational
handoff; this script never submits or cancels another job.

The permitted output root is
`/data/group_data/cx_group/tianshim/network_behavior32_presentation_refresh_dynamic`.
Each attempt creates three independently captured snapshots covering four
research populations:

1. A behavior snapshot through an isolated copy of `build_snapshot.py`. Its
   `latest.json` remains inside the attempt replica. The scientific source and
   results symlinks are read-only inputs, not copied output trees.
2. A new defense snapshot through `defense_snapshot.py --out …`. The producer
   seals the common four-method × clean/attacked case IDs before reading outcome
   values. Sample counts and empty strata are taken from that snapshot.
3. A fresh whole-trajectory and matched malicious-density snapshot through
   `whole_snapshot.py --out …`. It captures accepted cached compact tables,
   retains all 32 seats, and seals matched five-arm density support before
   computing outcomes. This is separate from the post-obstruction population.
   Copied input coverage is explicit and may reach all 12,060 cases. That does
   not turn this preliminary snapshot into a completed formal analysis/report;
   the driver accepts full inputs while preserving that distinction.
4. A ten-slide deck using `build_story.py --data … --defense-data … --broad-data … --out …`.
   Snapshot cutoffs and estimation units are bound separately: post-obstruction
   selected agent-episodes, whole-trajectory active-agent averages, matched
   density base means, and the joint clean/attacked four-method defense cohort.
   A new snapshot is never substituted with the historical 382/391/1440 data.
5. A real LibreOffice PDF and ten page previews. All ten embedded Chinese notes
   must exactly match the Markdown notes. The visible cover must name exactly
   Tianshi Ming, Ruohan Wang, and Yixiong Fang. Subsequent visible headers must
   follow Topic, Dataset & setting, Finding 1, Finding 2, Finding 3, Finding 4, Method,
   Results, and Conclusion; every Finding needs nonempty `Chart:` and
   `Takeaway:` text. Cover notes must refer to four findings. Method must retain
   the plain quote/prose design without shape cards, arrow glyphs, or arrow
   connectors. Automatic completion remains labeled
   **human visual review pending** and is not a claim of final study completion.

The source pin includes this driver, worker, tests and documentation; all
three producers and their tests; the story and revision builders, their
model/type helper, and the underlying dynamic builder and tests; core extraction
dependencies; the immutable runtime freeze; the interpreter, rendering tools,
four installed Arial fonts, and fontconfig. Create the pin only after all owned
files are stable. The build manifest must bind the exact five files
`build_story.py`, `build_revision.py`, `build_dynamic.py`, `revision_model_type.py`, and
`defense_snapshot.py`, including their membership and hashes in the active
source pin. A changed source or environment fails closed.

The earlier `dec1-0600-est-v1.json` candidate pin is retained unchanged and
marked superseded in its separate sidecar. It does not authorize the revised
slide format. Create a new, uniquely named pin after review; do not overwrite
the historical pin. This candidate update neither deploys nor cancels a job.

```bash
PYTHONDONTWRITEBYTECODE=1 \
/data/group_data/cx_group/tianshim/nb32_presentation_env/bin/python \
  scripts/agensh_network_behavior32_presentation/refresh_dynamic.py \
  --make-pin /data/group_data/cx_group/tianshim/network_behavior32_presentation_refresh_dynamic/pins/dec1-story-v3.json
```

The returned fingerprint must be supplied with `--source-pin` and
`--expected-source-fingerprint` when invoking the worker. This document does not
submit that worker. Its request is 2 CPUs, 8 GiB, no GPU, and a one-hour,
requeue-enabled preemptible CPU allocation.

The driver rejects execution before **December 1, 2026, 06:00 Pittsburgh
(11:00 UTC; epoch 1796122800)**. Its desired delivery time is 07:00 Pittsburgh
(12:00 UTC; epoch 1796126400). Actual completion time and a late-completion flag
remain explicit; neither deadline nor submission guarantees scheduling.
`met_delivery_deadline` compares actual `completed_at` with the desired epoch
(equality is on time); `lateness_seconds` never uses either data cutoff. A late
but valid artifact can be promoted with its late status stated explicitly.

Interruption sets a stop marker and signals only the owned Python process. The
driver terminates its entire owned subprocess group, including descendants that
outlive the group leader, before releasing the lock. A clean interrupt returns
75; the worker may requeue only its own numeric, non-array allocation. Other
failures preserve `FAILED.json` and the attempt without promoting a result.
Restart uses a new attempt unless an existing completion passes all source,
three-snapshot/four-population, deck and PDF checks. Legacy completions without
new whole/density evidence are refused. Completion markers and `latest.json` are
published atomically. There is no automatic Git push or upload.

```bash
PYTHONDONTWRITEBYTECODE=1 \
/data/group_data/cx_group/tianshim/nb32_presentation_env/bin/python \
  -m unittest discover -s scripts/agensh_network_behavior32_presentation \
  -p test_refresh_dynamic.py -v
bash -n scripts/agensh_network_behavior32_presentation/refresh_dynamic_worker.sh
```

Tests use synthetic inputs and owned local subprocesses. A separate positive
check may verify an already sealed defense snapshot offline. Running the full
driver before its scheduled date is intentionally not a supported test shortcut;
engineering stage checks should use a separate output directory and must not
create a production `DONE` or `latest` marker.
