# Automatic final cost reporting

This separate CPU driver runs only after core analysis job **11326340** succeeds.
It does not alter that job, any experiment, pinned scientific source, source data,
or existing operator. The parent submits it after review; the driver itself has
no submission capability. It runs the stable standalone cost report and renderer
with `/home/tianshim/.venvs/kvpacket-paper/bin/python`, not the board environment.

Its fixed corpus is main-v3, runtime **file hash** `9ed9e2e1365ea4e8cdb44d8782e0e62284e9c36772a08fd8e6e53041b136ac3d`.
The freeze JSON's internal `source_sha256` is a different field and is not used as
that runtime identity. The core analysis source fingerprint is
`3dfe6145c369980738b311322c1996caea73763e1fe811b5c456d31552777134`.

After the new driver files have passed review, create a new pin:

```bash
/home/tianshim/.venvs/kvpacket-paper/bin/python scripts/agensh_network_behavior32_operations/cost_report_driver.py \
  --make-pin <new-source-pin.json> \
  --out /data/group_data/cx_group/tianshim/network_behavior32_reporting_v3_cost
```

The pin binds the exact sixteen driver/test/doc, reporting and used v3 helper
files, main registration and runtime freeze, output/corpus paths, interpreter,
NumPy, Matplotlib and Pillow versions. Keep these files unchanged once submitted.
Root's reviewed submission command is:

```bash
sbatch --dependency=afterok:11326340 \
  --comment=nb32-v3-final-cost-<source-fingerprint> \
  scripts/agensh_network_behavior32_operations/cost_report_worker.sh \
  --source-pin <new-source-pin.json> --expected-source-fingerprint <fingerprint> \
  --out /data/group_data/cx_group/tianshim/network_behavior32_reporting_v3_cost
```

The worker requests two CPUs, 16 GiB, two hours, zero GPUs and a 120-second advance
signal in brisket/brisket_qos. Its exact existing controller job name lets the
parent record the CPU submission in `main-v3/controller/submission-cost-report-*.json`
for the current accounting inventory. The Slurm dependency is not sufficient proof:
the driver still requires the complete content-verified 12,060-case/385,920-seat
certificate and every reporting verifier.

## Output and restart contract

The output root lies on group storage, outside runtime/core/feature/repository
trees. A nonblocking `.cost-report.lock` admits one writer. Every fresh invocation
uses a new `attempt-UTC-uuid` with `report/`, `figures/`, immutable `launch.json`,
stage stdout/stderr and an atomically updated status. Partial attempts stay intact.
Report and figure directories are never renamed: their manifests bind absolute
paths. Successful attempts become immutable once `DONE.json` is written last.

DONE binds source pin/path/hash/fingerprint, exact core completion binding, unique
attempt, report/figure manifest paths and hashes, one runtime freeze and full counts.
It is created without overwrite only after the report verifier rederives its small
tables and the figure verifier checks the complete gallery. On restart a DONE is
revalidated. A fully validated `status.phase=complete` attempt whose final DONE
write was interrupted can be independently validated and promoted. Other partial
attempts are preserved and a fresh CPU-only derivation starts. Changed sources,
corpus identities or output bytes fail closed, not silently resubmitted.

USR1 and SIGTERM cause exit 75 after terminating and reaping the active CLI process
group, normally within five seconds (ten-second forced termination bound). A
per-invocation stop file protects the worker/Python startup signal window. A
separate readiness marker is written only after Python has installed both signal
handlers; the wrapper never forwards a signal to an unready child. Early requests
stay in the stop file and produce exit75 at Python startup. The
wrapper forwards both signals and can requeue only its own scalar Slurm job when
the driver exits 75. Repeated signals during cleanup keep waiting until the child
has exited, then recover its actual status rather than a signal-interrupted wait
status. `COST_REPORT_SELF_REQUEUE=0` disables that behavior for tests
or an intentional stop. Other failures remain failures and never create DONE.
The final completion transition blocks signals briefly to avoid a half-sealed
status/DONE pair; no long computation is protected from interruption.

This job generates and validates a supplement only. **It does not archive or
upload it.** Existing closed core/environment/post archive jobs omit this separate
output root. After completion, independently archive the whole reporting output,
attempts, pin, submission/log and review proof; verify the later GitHub publication.
