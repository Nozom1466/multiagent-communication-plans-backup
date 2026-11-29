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

## Terminal first calibration and current registration

- `calibration-v1-terminal.tar.zst`: the full first-calibration directory after all five allocations ended, including sixteen accepted episodes and the retained incomplete Phi attempt. Four of the twenty registered cases remain unaccepted; this is not a claim that all twenty succeeded or finished. The corrected eighty-case pilot is separate.
- `main-v2-registration.tar.zst`: the exact frozen v2 source, analysis registration, 12,060 formal case specifications, eighty pilot specifications, resource allocation and actual private-prompt/tool inventory. This archive has no v2 outcome data. Its runtime freeze is `6ed37298ee29907bb9a1a058bb5b0b244a5af8cedea3af0eebc4ad6df09325bc`.

## Closed v2 pilot shards

- `pilot-v2-c0-qwen-closed.tar.zst`: all sixteen Qwen pilot episodes, all their attempts and closed service/scheduler logs; 141 files and 1,169,518,073 uncompressed bytes.
- `pilot-v2-c4-all-models-closed.tar.zst`: all sixteen four-family pilot episodes, all their attempts and closed service/scheduler logs; 147 files and 1,134,937,891 uncompressed bytes.

Both shards passed all 192 accepted-evidence file hashes across their 32 cases. Every archive member was independently rehashed and the source inventories were unchanged before and after packaging. These are engineering pilots, not formal findings. The other pilot shards and formal outcomes are not included in these two snapshots. Each accompanying remote-verification file, when present, identifies the exact GitHub commit downloaded and checked.

## Engineering review evidence

`large-engineering-evidence-01.tar.zst` is a Git LFS payload containing 209 files: the sealed 67-pilot feasibility review with exact selected/excluded case lists and replay scripts; independent statistics, controller and paper-gate reviews; methods-layout evidence; a timestamped resource-accounting snapshot; and startup/recovery/submission records. It is 120,759,950 bytes before compression and 1,528,433 bytes archived. It is not the full 80-pilot cohort or any formal result.

The payload and member manifest were downloaded and verified at commit `f252fdb4bfdb74cec9440005cf9940dc087e894f`. Use GitHub's download button or Git LFS to obtain the payload if a local checkout contains only its small pointer. [Large-data delivery procedure](../../scripts/agensh_network_behavior32/BACKUP_DELIVERY.md) records storage locations and verification requirements.
