# Isolated publication of closed raw-study archives

This worker publishes only the archive watcher's sealed pilot/formal shard bundles. It does not run experiments, change frozen code, submit model jobs, edit the existing Git working tree, or declare the study complete. Actual GitHub mutation requires `--execute` and the exact publisher/worker source fingerprint. Default invocation only verifies the closed archive.

## Inputs and checks

The fixed outbox is `/data/group_data/cx_group/tianshim/network_behavior32_archive_outbox`. Accepted labels are `large-main-v3-shard-000-<freeze12>` through `179`, and pilot `000` through `004`; each directory must contain the last-written `<label>.SEALED.json`. The runtime is always the frozen `main-v3` registration. The seal lists exact file basenames, sizes and SHA-256 digests, the complete registered shard case list, its accepted-DONE digest, and verified closure flags. Publication remains `snapshot_only=true, study_complete=false`.

Only the named compressed payload parts, member inventory, archive inventory, coverage, source provenance and seal are accepted. No unlisted file, symlink, model weight, credential path or runtime database is uploaded. Captured serving-session `logs/<session>/models/*.log` is allowed; this is a log directory, not model storage. Every tar member must be a regular file in the exact closed episode/session/shard or registered source/proof scope. The publisher streams the decompressed archive once and independently checks every member against the hash inventory. Changed source bytes or an inconsistent registration stop that bundle.

Unchanged closed bundles reuse this process's validated metadata stamps on later polling cycles; a restart performs full verification again. Completed publication markers avoid repeatedly scanning archived raw trajectories. No task score is read or used to select a shard.

## Git transaction

The publisher owns `/data/group_data/cx_group/tianshim/network_behavior32_backup_publisher/clone`, an independent clone with an explicit ownership marker. It cannot be inside the original repository or share its Git directory. It does not use a linked worktree. Clone staging and interrupted working trees are preserved on group storage, not reset or cleaned. A partial clone is built privately and renamed only after cloning succeeds. LFS smudging is disabled, sparse checkout limits materialized files, and every Git command uses the group LFS cache through `-c lfs.storage=...`.

The only destinations are new filenames below `backups/2026-11-29-network-behavior/`. Existing identical bytes are idempotent; an existing different file is a hard hold. `.gitattributes`, README files, other sources and existing files are never staged. The current remote LFS attribute is required, and the staged pointer must match the sealed payload's object SHA and length.

One group-storage flock serializes publisher instances. Each transaction fetches fresh `origin/main`, stages only exact permitted additions and uses an ordinary fast-forward push. A racing update causes at most four fetch/rebuild attempts for this publisher's unpublished additions. There is no force push, automatic merge, remote overwrite or rewrite of someone else's commits. A dirty owned clone is moved intact to `interrupted-clone-*`; a fresh clone reconstructs the exact additions. Unexpected original/worktree identity stops publication.

A successful Git push is insufficient. Every payload is downloaded from the GitHub media URL at its exact commit and rehashed; JSON/gzip metadata use the raw URL. Downloading an LFS pointer cannot satisfy the payload digest. Only then is a new per-label `remote-verification.json` added in a second commit. That proof is also downloaded and rehashed, and both commits must be reachable from remote main. Only after these checks does the worker write its local `state/<label>/PUBLISHED.json`. This final receipt binds the seal, data commit, proof commit and proof hash. Proof/payload failures preserve all source files and transaction journals. A restart re-verifies preserved proofs rather than trusting their claims.

## Invocation and persistence

```bash
python scripts/agensh_network_behavior32_operations/isolated_publisher.py --source-hash

# Full archive verification, no Git clone/push:
python scripts/agensh_network_behavior32_operations/isolated_publisher.py \
  --expected-freeze 9ed9e2e1365ea4e8cdb44d8782e0e62284e9c36772a08fd8e6e53041b136ac3d

# Only after independent review, use the returned source fingerprint:
python scripts/agensh_network_behavior32_operations/isolated_publisher.py \
  --execute --watch --expected-source <fingerprint> \
  --expected-freeze 9ed9e2e1365ea4e8cdb44d8782e0e62284e9c36772a08fd8e6e53041b136ac3d
```

The worker requests one brisket CPU, 8 GiB, no GPU, and two days. Use its explicit `nb32-main-v3-controller` job name and a separate immutable `controller/submission-publisher-*.json` ledger for existing accounting. Optional `PUBLISHER_SELF_REQUEUE=1` requeues only that CPU worker after its own USR1 shutdown. Startup tests SSH access noninteractively from its actual compute node without an agent socket; no private key contents or credentials are printed. USR1 stops new publications, interrupts only the publisher's own Git process group when necessary, and exits 75. Remote downloads check shutdown on each chunk. The next allocation examines remote bytes before resuming.

An initial noninteractive Git network failure is journaled and retried in watch mode, including after a two-day requeue; identity/path/hash failures are not treated as network retries. `--label <exact-label>` restricts a one-shot integration check to one sealed bundle. Network failures preserve the pending bundle and retry on later polling cycles; identity/hash/conflict errors remain held for the process and are logged. No failure is silently relabeled published. The current 24-GPU study scheduling and scientific cases are unaffected. This worker only handles raw shard archives; final analysis/report archives need their own separately reviewed closure contract.

## Verification boundary

Local tests use real temporary bare Git repositories and real LFS clean/staged pointers to test append-only commits, concurrent fast-forward races, conflict rejection and preservation of unrelated work. Their media endpoint is deliberately mocked using the test LFS cache: the standalone file adapter inherits the per-command cache setting, so this is **not** evidence of a remote payload transfer. Separate HTTP tests reject pointer bodies, wrong lengths/hashes and interrupted reads. Final launch acceptance must use a root-authorized real GitHub publication of the sealed Qwen pilot and actual media downloads.
