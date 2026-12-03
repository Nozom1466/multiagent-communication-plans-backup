# Eight-agent credit-safeguard evidence

These archives belong to the separate December 2–3 credit-score experiment.
They do not replace earlier 32-agent results. Each archive was decompressed and
rehashed before publication; `.members.json.gz` lists every original path, byte
count and SHA-256. Remote download receipts are saved separately.

- `engineering-revisions`: all preserved attempts from earlier implementation revisions, including the audit-rejected stale-evidence cases. **Excluded from final effectiveness comparisons.**
- `reference-scope-review`: the preceding 13 accepted engineering cases and unfinished attempts, plus the five final full-card integration checks. These remain engineering evidence, excluded from the formal effect table.
- `native-plumbing`: deterministic service and write-guard checks. **Not language-model behavior or effectiveness data.**

The revised 18-case engineering cohort and 180-case evaluation are still running
or pending. Their complete raw trajectories and final analysis will be added
when closed. Do not interpret these first two archives as the completed study.

Archives use Git LFS. Download with `git lfs pull`, then verify the SHA-256 in the
inventory and extract with `tar --zstd -xf ARCHIVE.tar.zst` into a new directory.
