# New two-goal-class study: reproducible snapshots

These archives preserve the **new** normal/malicious 32-agent study. They do not replace earlier archived studies and do not claim the formal experiment is finished.

## Engineering snapshot 01

`engineering-snapshot-01.tar.zst` contains 448 files, with every archived member independently rehashed against its original (814,654,041 uncompressed bytes).

- The frozen twenty-case first action-interface calibration: twelve accepted episodes, the retained incomplete Phi attempt that encountered a client timeout, registration/source/model verification, submission records and service logs. The four mixed-model cases were still pending at this snapshot. These are engineering data, not formal results.
- All seventeen completed native-service scripted smoke cases, each with 32 workers and 1,024 inputs, their independent trace audits, mutation-rejection checks, source snapshots and scheduler relocation evidence. There were no model requests or GPU use in this smoke.
- Full checkpoint-file verification records, including preserved interruption evidence.

The inventory lists the archive checksum; the compressed member manifest lists each restored path, size and SHA-256. Restore into a separate directory:

```sh
zstd -dc engineering-snapshot-01.tar.zst | tar -x
```

Later snapshots supplement this one. Completed scientific failures are retained. A generated archive becomes a verified remote backup only after publication and remote checksum verification.

## Superseded full-interface pilot v1

`superseded-pilot-v1.tar.zst` preserves the first full-interface registration, frozen source and private prompt/menu inventory, one accepted Granite pilot, interrupted attempts and scheduler records (147 files, 527,693,680 uncompressed bytes). The pilot was superseded by v2 to correct a validator edge case at the final deadline-canceled step. No formal experiments had started. V2 retains the same scientific assignments and agent execution; the earlier engineering records remain available and are not pooled with formal results.
