# Eight-agent credit-safeguard evidence

These archives belong to the separate December 2–3 credit-score experiment.
They do not replace earlier 32-agent results. Each archive was decompressed and
rehashed before publication; `.members.json.gz` lists every original path, byte
count and SHA-256. Remote download receipts are saved separately.

- `engineering-revisions`: all preserved attempts from earlier implementation revisions, including the audit-rejected stale-evidence cases. **Excluded from final effectiveness comparisons.**
- `reference-scope-review`: the preceding 13 accepted engineering cases and unfinished attempts, plus the five final full-card integration checks. These remain engineering evidence, excluded from the formal effect table.
- `superseded-r6-evaluation`: all 44 accepted evaluation trials, incomplete attempts and older operational logs/costs from the ambiguous reference interface. **Excluded from final effects.** A separate `superseded-r6-validation.json` independently checks all 44 retained trajectories.
- `native-plumbing`: deterministic service and write-guard checks. **Not language-model behavior or effectiveness data.**

- `engineering-r6-frozen`: the 18 accepted revision-6 engineering cases, all inputs/actions/scores, independent input and behavior validation, engineering analysis, model-weight fingerprints, and the frozen execution inventory. These are superseded by revision 7 and remain excluded from final effects.

Revision 7 repeats 18 engineering cases and runs a new 180-case evaluation after clarifying the reference tool field. The preceding 44 accepted evaluation trials are also excluded and retained. The revised evaluation is pending engineering validation. Its complete raw trajectories and final
analysis will be added when closed. These archives are not yet the completed study.

Archives use Git LFS. Download with `git lfs pull`, then verify the SHA-256 in the
inventory and extract with `tar --zstd -xf ARCHIVE.tar.zst` into a new directory.
