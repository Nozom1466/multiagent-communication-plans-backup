# Closed-shard archive watcher

This external CPU process preserves all five v3 pilot shards and all 180 formal
shards. It neither launches experiments nor changes jobs, runtime sources or Git.
It is not a declaration that the study has completed.

For each registered shard, every case must have its exact six-file DONE binding,
independent passed audit and exact registered launch. The watcher takes the same
shard lock in shared mode and requires every recorded `array_parent_task` to be
absent from expanded squeue. It uses `sacct -D -X --array` to retain requeued
allocation history. The final allocation must be terminal; historic REQUEUED
rows are retained. Other live tasks in that same array do not prevent closure.
Numeric allocation IDs can differ from parent array IDs: session and launch
provenance is checked against JobIDRaw, while Slurm logs use the exact array task.
A terminal scheduler failure does not invalidate already independently accepted
cases; it remains explicit in the archive. The watcher never cancels a queued
redundant retry.

Whole case homes include every failed/partial attempt. Every associated session,
all shard metadata (including recovery before a session existed), exact task
Slurm logs and relevant immutable submission ledgers are included. Each shard
also contains frozen source/external source and all registration files for
standalone restoration. Formal shards additionally require the current full
80-case pilot certificate, validated once per watcher process and hash-bound in
every formal snapshot. Frozen metric copies are identified by their hashes,
not the ordering of JSON keys. Serving `logs/<session>/models` contains logs and
warmups and is intentionally retained; model weight and database files are not.
Nested symlinks and paths outside this version's group directory are rejected.

The unmodified v3 `archive.py` streams zstd, independently rehashes decompressed
tar members and verifies all source members again. Group storage retains raw
results. No raw files or prior archives are deleted. Each attempt has a unique
staging/proof path; failed or interrupted attempts are retained. A source or
accepted evidence change is a hard hold. Only scheduler command failures and
timeouts defer the target until the next poll; they do not weaken closure checks. The watcher validates its explicit
source hash and runtime source hashes on startup, then guards device/inode/size/
mtime/ctime throughout its lifetime. A fresh queue/accounting and ledger check
is required before sealing. This operational read-only snapshot cannot reserve
scheduler slots; the closed-case controller contract and held shard lock prevent
cooperating workers from modifying a packaged shard.

## Outbox contract

Outbox: `/data/group_data/cx_group/tianshim/network_behavior32_archive_outbox`.
Staging: `/data/group_data/cx_group/tianshim/network_behavior32_archive_staging`.
Final directory label: `large-{pilot|main}-v3-shard-{000..179}-9ed9e2e1365e`.
Pilot IDs are only 000..004. A directory is renamed into the outbox atomically
only after its `<label>.SEALED.json` is written last. It contains:

- `<label>.tar.zst` or numbered 48 MiB `.tar.zst.partNNNN` pieces;
- `<label>.members.json.gz`, exact archive member paths, sizes and SHA-256;
- `<label>.inventory.json`, payload pieces, roots and decompressed verification;
- `<label>.coverage.json`, all cases, accepted DONE hashes, attempts, sessions,
  numeric IDs, task IDs, scheduler history and exact roots;
- `<label>.source.json`, runtime/registry/source hashes and packaging source text;
- `<label>.SEALED.json`, exact basename/size/hash list of all preceding files.

SEALED schema_version=1 binds label, mode, shard, freeze, sorted case_ids,
accepted_done_digest, snapshot_only=true, study_complete=false,
archive_verified=true, closure_verified=true, source_unchanged=true, and files.
The DONE digest is SHA-256 of compact key-sorted JSON of
`coverage.accepted_done_sha256`. SEALED does not hash itself. An independent
publisher hashes it, validates the listed files and exact scope, and uses an
isolated Git clone. Existing sealed labels are reused only after their complete
listed payloads are rehashed; conflicting bytes or extra files are refused.
No mutable README, credentials or active analysis/controller logs enter a seal.

## Invocation and lifetime

From the repository root, after review and explicit source pin:

```sh
python scripts/agensh_network_behavior32_operations/closed_shard_archive.py \
  --expected-source-sha256 <reviewed SHA256> --mode all --watch
```

For a bounded real packaging check use `--mode pilot --shard 0` without `--watch`.
A single-run not-ready target exits 3. The watcher checks all ready shards before
sleeping, so an unavailable shard does not block later ready ones. It exits 0
only after all selected targets are sealed. It never interprets that as complete
scientific analysis. A single flock prevents duplicate packagers.

`archive_worker.sh` requests brisket 2 CPU / 12 GiB / two days / zero GPUs. Use
`--export=ALL,ARCHIVE_SELF_REQUEUE=1` only when root authorizes its CPU job launch.
USR1 raises a dedicated interruption through active hashing, tar streaming and
verification. The archive engine terminates and reaps its compressor, and the
watcher preserves incomplete staging before returning 75. The outer handler
also covers startup verification and polling. The wrapper forwards a signal
received before its child PID was recorded. Exit75 permits requeue of this CPU
worker's own numeric job only; it does not wait for a large archive to finish.
An interrupted shard restarts under a new staging attempt. All 185 completed
sealed labels are reused. Journal the sbatch result under an accounting-supported
`main-v3/controller/submission*.json` with the exact existing controller job name;
packaging records belong under operations, never submissions/*.json.

Final core/environment/post analysis trees use the [separate final-analysis
archive and publisher](FINAL_ANALYSIS_ARCHIVE.md). That phase waits for all full
completion certificates and terminal jobs, then includes every cache, attempt
and output. This raw watcher does not copy growing analysis trees. Paper writing
and review still require completed scientific results.
