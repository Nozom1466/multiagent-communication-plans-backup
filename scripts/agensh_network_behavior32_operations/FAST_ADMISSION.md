# Scheduling with already verified evidence

This separate operational controller addresses repeated multi-gigabyte hashing
inside the submission lock. It does not change any agent, trial, ordering,
resource bundle, source freeze, success criterion, or final scientific validator.
It is a candidate only until independently reviewed and explicitly deployed.

The exact original `watch.Controller` state machine is subclassed. Every observed
accepted case is checked against its registration and six-file DONE marker. An
existing core feature cache may supply prior full verification only when its
manifest hash, case/attempt identity, extractor/auditor hashes, cohort, source
fingerprint, DONE hash, and every evidence/output stat all agree with the frozen
extractor's `_fast_cached` contract. Stat identity includes device, inode, size,
nanosecond mtime and ctime, and absence of alternate audit/DONE paths. This is a
trusted-local-filesystem change detector, not a new content-hash guarantee.

Missing or changed hints fall back to the original `main_run.valid_done`; malformed
accepted markers or conflicting identities are a hard hold. A successful full
fallback may be reused within this one process only while those same evidence
stats and registration/DONE hashes remain unchanged. A changed raw file cannot
inherit the old acceptance merely because its DONE marker stayed unchanged.
Device numbers are never removed to improve reuse: a different mount identity
forces full fallback. The established core analyzer currently runs on
`babel-t9-20`; a replacement on the same node has the best chance of exact reuse.

The operational pin binds the unchanged runtime sources, original controller,
core source closure, pilot certificate, the new operator, and actual interpreter.
It is verified before importing those modules, then stat-checked during use. The
pilot's 80 cases retain the same evidence checks. Final completion still calls
the unmodified `main_run.status('main')`, which rehashes the entire accepted raw
corpus. Core/environment/post scientific completion and publication gates are
unchanged and do not consume this operator's acceptance memo.

The original `build_plan` supplies byte-for-byte worker commands, registered
array order and resource assignments. The adapter retains the controller lock
and shared submissions lock, verifies all active own arrays through the existing
capacity helper, includes actual other-user-owned GPU allocations, and retains
the 24-GPU planning ceiling. It refuses `ACTIVE > throttle` rather than letting
the frozen planner undercount an array. It defers a whole-array submission known
to exceed the current preempt-QoS 100-task limit; it does not split/reorder arrays,
raise/lower throttles, cancel jobs, clear diagnoses, or impose a compute budget.
All standard sbatch result ledgers remain in the existing submissions directory.
The original controller's source-bound `controller/submit-bin/sbatch` wrapper
and submission ledger are included in the new pin. The worker retains that exact
PATH prefix, and every executing submission checks its resolved executable.
Thus the previously registered `--exclude=babel-m5-32` operational exclusion is
preserved; accidentally bypassing the wrapper with `/usr/bin/sbatch` is refused.

Signals interrupt expensive scans promptly. During a single sbatch RPC and its
durable result-ledger write only, interruption is deferred so an acknowledged
job is recorded before exit 75. There is no automatic sbatch retry; controller
shutdown during a hung sbatch remains an RPC ambiguity requiring diagnosis, as
with the original submitter. The worker readiness/stop-file handshake handles
signals before Python installs handlers. Repeated signals retain the actual
child exit status; self-requeue requires exit 75 and the worker's own scalar ID.

## Review and launch plan (not deployed)

```bash
/home/tianshim/.venvs/kvpacket-paper/bin/python -m unittest discover \
  -s scripts/agensh_network_behavior32_operations -p test_fast_admission.py -v
bash -n scripts/agensh_network_behavior32_operations/fast_admission_worker.sh
/home/tianshim/.venvs/kvpacket-paper/bin/python \
  scripts/agensh_network_behavior32_operations/fast_admission.py \
  --make-pin /data/group_data/cx_group/tianshim/network_behavior32_main_v3/operations/fast-admission-pin-NEW.json
```

Do not start a replacement while the original controller owns `controller/lock`.
An operator must first preserve its source/state/Slurm evidence and arrange an
authenticated handoff. This module does not perform that handoff. After explicit
approval, the worker takes `--source-pin PATH --expected-source-fingerprint SHA
--execute --interval 60`. Without `--execute`, it cannot submit jobs or save the
controller state, but a complete observation may still perform costly full
fallbacks. No scheduler command is implied by making a pin or running CPU tests.

For a limited live check, construct `Guard`, `Evidence` and inspect at most a few
known core index entries. Record their exact metadata/cache hashes and counters,
require zero original full fallbacks, and do not read outcomes or invoke
`Controller.step`, `Submitter.submit`, or any scheduler-mutating method. Existing
cache source manifests expose provenance without scanning raw traces.
