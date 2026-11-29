# Final analysis preservation and publication

These two external CPU workers are independent of the running raw-shard watcher.
They do not change experiments, frozen analysis scripts or scientific results.
No full analysis has completed at implementation time. Tests use operational and
synthetic fixtures; a future final bundle must pass the actual completion gates.

`closed_analysis_archive.py` waits for all three registered completion files:

- core `analysis/3dfe6145.../main/analysis_complete.json`;
- environment `environment/557d6a3a.../DONE.json`;
- post-obstruction `post-obstruction/0324bbbf.../DONE.json`.

It requires the exact registered 12,060 cases, 385,920 agent seats, full content
verification with zero stat-cache reuse, the same runtime freeze and the exact
three source fingerprints. It independently checks the core certificate's
accepted DONE hashes, output hashes and all per-case feature output hashes.
It calls the unchanged pinned environment/post verification functions to check
their complete evidence and gallery bindings. It does not rerun models or compute
new scientific estimates. No large output is read while completion markers are
absent. The current registered three analysis jobs and all requeued allocation
history must be terminal and absent from the queue, checked before shared locks
and again after packaging. The jobs are 11326340, 11326341 and 11326342; their
actual immutable submission ledgers determine the authorized job names/logs.

The bundle contains the WHOLE core analysis version, including both pilot and
formal feature caches, intermediate runs, interrupted attempts, logs and source
snapshot. It also contains the WHOLE environment and post-obstruction version
directories, not only their successful galleries. Exact job logs, submission
ledgers, source pins, frozen registration/source trees and a unique closure proof
are included. Other growing operations or result trees are forbidden. The
unmodified archive engine checks every source before/after and independently
rehashes every decompressed tar member. No raw or partial data is deleted.

The final outbox label is `large-analysis-v3-final-9ed9e2e1365e`. Files use the same
payload/members/inventory/coverage/source/SEALED naming as raw bundles. Its seal
uses `mode=analysis_final`, `registered_episodes=12060`, `all_agent_seats=385920`,
`case_ids_digest`, three `source_fingerprints` and `certificate_sha256` values.
Coverage includes all sorted case IDs, exact roots, job IDs, scheduler histories
and completion bindings. `analysis_complete=true` describes analysis only;
`paper_complete=false`, `snapshot_only=true`, `study_complete=false` remain
explicit. SEALED is written last inside a private unique staging attempt, then
its directory is renamed atomically into the outbox. Interruptions preserve
partial staging/proofs and never rewrite a prior sealed bundle.

`final_analysis_publisher.py` defaults to validation only. It accepts only this
one label and this `analysis_final` contract. It independently checks all file
hashes, compressed payload and tar members, exact allowed roots, and the complete
current file-name/size set of all three closed trees. It rechecks completion and
source bindings. Only explicit `--execute --expected-source <fingerprint>` permits
Git writes. The generic, reviewed `isolated_publisher.Publisher` performs exact
allowlisted new-file commits, fast-forward conflict handling, independent remote
payload downloads and a second append-only verification proof commit. Its clone
and lock live at `/data/group_data/cx_group/tianshim/network_behavior32_final_analysis_publisher`,
separate from both the main workspace and the raw publisher. Their shared LFS
cache is content-addressed; ordinary remote fast-forward handling resolves their
concurrent pushes. A completed remote proof is required before PUBLISHED.

Both wrappers request brisket 2 CPU / 12 GiB / two days / zero GPUs. Parent controls
actual submission and journals each job under the existing accounting-supported
controller ledger convention. The producer accepts `--expected-source-sha256
<SHA> --watch`; the publisher accepts `--execute --expected-source <fingerprint>
--watch`, with fingerprint printed by `--source-hash`. Self-requeue requires the
explicit worker environment flags `FINAL_ARCHIVE_SELF_REQUEUE=1` and
`FINAL_PUBLISH_SELF_REQUEUE=1`. Signals cover the spawn/PID-assignment race.
The producer raises an immediate dedicated interruption through the archive
engine's cleanup, terminates zstd and exits75. The publisher immediately unwinds local validation contexts; during Git/download
transport it sets the reviewed transport STOP flag and lets that code terminate
its entire owned process group before releasing the clone lock. It exits75. Only each worker's own numeric
CPU job may be requeued. Scientific jobs are never modified.

There is no claim here that the final research paper has been written or uploaded
to Overleaf. The archive preserves complete inspectable analyses for that later
writing step.
