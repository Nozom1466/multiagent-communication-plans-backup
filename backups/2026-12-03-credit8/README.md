# Eight-agent credit-safeguard evidence

These archives belong to the separate December 2–3 credit-score experiment.
They do not replace earlier 32-agent results. Each archive was decompressed and
rehashed before publication; `.members.json.gz` lists every original path, byte
count and SHA-256. Remote download receipts are saved separately.

- `engineering-revisions`: all preserved attempts from earlier implementation revisions, including the audit-rejected stale-evidence cases. **Excluded from final effectiveness comparisons.**
- `reference-scope-review`: the preceding 13 accepted engineering cases and unfinished attempts, plus the five final full-card integration checks. These remain engineering evidence, excluded from the formal effect table.
- `native-plumbing`: deterministic service and write-guard checks. **Not language-model behavior or effectiveness data.**

- `engineering-r6-frozen`: the final 18 accepted engineering cases, all inputs/actions/scores, independent input and behavior validation, engineering analysis, model-weight fingerprints, and the frozen execution inventory. Engineering outcomes remain excluded from formal effects.

The 180-case evaluation is still running. Its complete raw trajectories and final
analysis will be added when closed. These archives are not yet the completed study.

Archives use Git LFS. Download with `git lfs pull`, then verify the SHA-256 in the
inventory and extract with `tar --zstd -xf ARCHIVE.tar.zst` into a new directory.
