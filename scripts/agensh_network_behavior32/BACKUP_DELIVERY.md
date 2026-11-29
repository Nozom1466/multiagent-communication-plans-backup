# Delivering the complete study evidence

The formal data remain on group storage. Two closed 16-case pilot shards measured
about 1.13–1.17 GB each before compression and 6.4–8.1 MB after compression. Their
extrapolation is 855–882 GB raw and 4.83–6.09 GB compressed for 12,060 cases; it is
not a bound. The measurements and their source inventories are preserved in
`large-engineering-evidence-01` and its member manifest.

## Verified transport

The repository uses ordinary Git for source, reports, compact tables and archive
inventories. Future payloads named
`backups/2026-11-29-network-behavior/large-*.tar.zst*` use Git LFS. Earlier small
archives remain in their existing form; no history was rewritten.

The first new LFS payload, `large-engineering-evidence-01.tar.zst`, was uploaded
at commit `f252fdb4bfdb74cec9440005cf9940dc087e894f`, downloaded through GitHub's
media endpoint, and matched SHA-256
`9569d105e90528ba20558f377508a39eceafca2f3323d9b13a77ea3970a0add6`.
This verifies that transfer, not a future storage allowance for every archive.
Any upload/quota failure must preserve the group copies and be reported accurately.

Use a group-backed LFS cache **per command**:

```bash
git -c lfs.storage=/data/group_data/cx_group/tianshim/network_behavior32_lfs_cache add <exact-backup-paths>
git -c lfs.storage=/data/group_data/cx_group/tianshim/network_behavior32_lfs_cache commit -m "Preserve closed study evidence"
git -c lfs.storage=/data/group_data/cx_group/tianshim/network_behavior32_lfs_cache push origin HEAD:main
```

No repository-wide or global storage setting was changed. Existing home LFS
objects remain untouched. Use exact paths and serialize Git writes with the main
operator; do not stage unrelated work or force-push.

## Closed shards and complete coverage

1. Verify all registered case IDs in the shard, their exact accepted DONE
   markers, all evidence hashes, closed service sessions and terminal job state.
   Preserve every earlier failed/interrupted attempt alongside the accepted one.
2. Package immutable roots through `archive.py`, with its destination explicitly
   set to `/data/group_data/cx_group/tianshim/network_behavior32_backup_staging`.
   `archive.create` hashes sources, verifies every decompressed archive member,
   checks sources again and splits payloads at 48 MiB. Do not package growing logs.
3. Copy only the next bounded publication batch into the tracked backup folder.
   Verify its bytes against the group archive and inventory before staging.
   Confirm the staged payload is an LFS pointer whose object SHA and size match
   the inventory; an ordinary Git binary is not the intended large-data route.
4. Publish, download the payload from the exact remote commit, and rehash it.
   Store a `*.remote-verification.json` record with commit, URL, bytes and SHA.
   Ordinary Git manifests use `raw.githubusercontent.com`; LFS payloads use
   `media.githubusercontent.com/media`. A pointer download is not a payload check.
5. Keep the original archive, the LFS object and every raw trajectory on group
   storage. After remote verification, the home working copy may contain only the
   exact committed LFS pointer. Before replacing it, check the independent group
   archive, group LFS object, remote proof and index pointer against the same SHA
   and size. Refuse to overwrite unrecognized local content. Write the pointer
   atomically and require `git diff --exit-code -- <exact-path>` to remain clean.
   Refresh that exact path with the group-cache `git add`, require the staged
   diff to remain empty, and check `git status`; this refreshes stale size metadata
   without changing the committed pointer.

The initial exact-path `checkout-index` attempt left an already-current payload
materialized, so it is not treated as proof of space reclamation. The verified
pointer procedure reduced this one working file to 132 bytes while retaining
both group copies and its checked remote object. Never inspect an unverified
binary with `cat`; check size and a bounded header first.

Track delivery at case/shard level, including superseded cohorts, partial
attempts, operations, final analyses and the report. A local archive or successful
push is not a claim that all experiments are backed up. Leave `study_complete`
false until the complete coverage inventory and remote round-trip checks pass.
