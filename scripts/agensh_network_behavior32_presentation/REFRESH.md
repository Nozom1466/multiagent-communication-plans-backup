# Scheduled preliminary presentation refresh

This separate CPU job refreshes the existing ten-slide presentation. It does not
run models, alter experiments, change the 12,060-case goal, or bypass the final
paper's complete-cohort gates. It must run after December 1, 2026 at 06:00
America/New_York (11:00 UTC; epoch **1796122800**). Desired delivery is 07:00 EST.
Slurm admission and preemption can delay completion; `--begin` is an earliest
start, not a reservation or completion guarantee.

The producer is copied byte-for-byte into each unique attempt's replica root.
Only its v3 code and study-input paths are symlinks to authoritative inputs.
Its early `latest.json` remains private to that attempt. The original snapshot
script, presentation builder and their existing latest pointers are untouched.
All source dependencies, the captured core fingerprint, presentation Python
packages, and LibreOffice executable/version are bound by the refresh pin.
The academic layout uses a pure white canvas, Arial, blue-gray figures, flat
shapes with a fixed 0.07-inch corner radius, and page numbers without decorative
footers. Both explicit and theme-inherited effects are removed from the PPTX.
Four genuine Arial font files and the isolated fontconfig configuration are
hash-bound by the pin. The builder refuses a substituted chart font; every
child process receives the isolated `FONTCONFIG_FILE` for LibreOffice export.
Font licensing/source evidence is stored separately; individual font files are
not redistributed in the repository.

The output root is
`/data/group_data/cx_group/tianshim/network_behavior32_presentation_refresh`.
Each source pin has a separate run directory and immutable attempts. The public
`latest.json` changes only after snapshot/input hashes, a saved ten-slide PPTX,
ten nonempty notes with Chinese text and matching embedded/Markdown content,
shape bounds, and an actually LibreOffice-rendered
ten-page PDF pass. PDF page previews are saved for subsequent human review.
Automatic checks are **not** visual acceptance; every published pointer says
`human_visual_review: pending` and retains the preliminary label.

The ten-slide story now includes the separately sealed defense comparison.
Behavior evidence is refreshed from the latest available accepted cases. Defense
evidence stays fixed at **November 30, 2026, 01:07 EST** (06:07:05.727741 UTC):
768 unique episodes, 96 matched blocks, 83 bases, all four methods in both clean
and one-malicious-agent networks. Its `manifest.json`, `method_outcomes.csv` and
`COHORT_SEALED.json` are pinned; the saved deck must bind that exact manifest,
summary and cohort. The refresh never regenerates or claims to update this
defense population. `DONE.json` and `latest.json` report the behavior and defense
timestamps separately, including `updated_by_this_refresh: false` for defense.
This is an interim matched subset, not completion of the full registered study.

The process has one output lock. A verified completed run is reused after
restart; incomplete/failed/interrupted attempts are preserved and a new attempt
is used. Completion markers use atomic rename, so interrupted JSON cannot appear
as a completed run. USR1/TERM stops the active subprocess group, returns 75, and the worker
requeues only its own scalar job. A stop-file/readiness handshake handles signals
before Python installs handlers, and repeated signals cannot lose exit 75.
Cleanup also covers descendants whose leader already exited: after a short TERM
grace, remaining live group members receive KILL and must stop before unlock.
The signal handler defers asynchronous exceptions throughout child management,
including cleanup entry; a 0.2-second wait poll observes shutdown requests.
Even the first signal during cleanup is propagated only after the group stops.
Nothing is automatically uploaded, emailed, or published externally. These
supplementary snapshots and decks need a later separate backup.
Archive the explicit snapshot/deck/rendered/previews/logs and pin artifacts;
do not recursively dereference the replica's input symlinks into live study data.

After the final builder and snapshot source are approved, create a new pin:

```bash
/data/group_data/cx_group/tianshim/nb32_presentation_env/bin/python \
  scripts/agensh_network_behavior32_presentation/refresh.py \
  --make-pin /data/group_data/cx_group/tianshim/network_behavior32_presentation_refresh/pins/dec1.json
```

Use the returned fingerprint. Parent owns actual submission; this document does
not submit anything. Set UTC explicitly in the **submission client's** environment:

```bash
TZ=UTC sbatch --parsable \
  --begin=2026-12-01T11:00:00 \
  --chdir=/home/tianshim/capstone/multiagent-communication-plans-backup \
  --output=/data/group_data/cx_group/tianshim/network_behavior32_presentation_refresh/refresh-%j.log \
  scripts/agensh_network_behavior32_presentation/refresh_worker.sh \
  --source-pin /data/group_data/cx_group/tianshim/network_behavior32_presentation_refresh/pins/dec1.json \
  --expected-source-fingerprint <PIN_FINGERPRINT>
```

The worker requests 2 CPU, 8 GiB, one hour, preempt/preempt_cpu_qos and zero GPUs.
Keep its submission ledger and source pin outside the experiment's sbatch-only
`submissions` directory. After submission, independently inspect the exact job's
`StartTime` using `TZ=UTC scontrol show job` and `TZ=America/New_York`; both must
describe the same epoch, no earlier than 1796122800.

Read-only timezone evidence collected November 30: localtime resolves to
`/usr/share/zoneinfo/America/New_York`. The same existing job 11331312 had start
`2026-11-30T01:44:04` under UTC and `2026-11-29T20:44:04` under New York; both map
to 1796003044. The driver independently refuses execution before the target epoch.

Tests are synthetic/operational and never read formal outcomes:

```bash
/data/group_data/cx_group/tianshim/nb32_presentation_env/bin/python -m unittest \
  discover -s scripts/agensh_network_behavior32_presentation -p 'test_refresh*.py'
bash -n scripts/agensh_network_behavior32_presentation/refresh_worker.sh
```
