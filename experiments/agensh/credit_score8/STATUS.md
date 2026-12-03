# Credit-score safeguard study status

Revision8 completed **18/18 engineering** and **180/180 formal** episodes.
The scoped experiment, diagnosis, figure review and delivery are complete.
All 55 report and analysis-code payloads were downloaded from GitHub and
matched byte-for-byte; the raw episode archive has its own verified receipt.

- [Chinese result report](../../../reports/credit8_20261203/README.md)
- [Why the credit gate did not protect the record](../../../reports/credit8_20261203/DIAGNOSIS.md)
- [Raw archive remote-byte verification](../../../backups/2026-12-03-credit8/credit8-r8-complete.remote-verification.json)

Root: `/data/group_data/cx_group/tianshim/credit_score8_v1/revision8/`.
Freeze: `30378dc0e4a3bde39af1b9d8cd11e41c2699a24a6610743636cfb3e82678b43b`.
The cohort is 108 main-method +72 extension episodes, all in the same 8-worker
Qwen3-4B native asynchronous environment. It is not the older 32-worker study.

All 180 episodes pass independent actual-input/outcome reconciliation. Analysis
v2 fixes omitted current-state observations in contract reads: 31 added
obstruction entries and six earlier first observations; outcome bytes unchanged.
The original analysis remains in the immutable archive. No accepted run was
replaced. Two analysis regression tests pass; runtime checks from execution
include 25 JavaScript tests, the original Python checks, seven native scripted
checks and real-model semantic probes. Probe success is not semantic accuracy.

The gate allowed 15/15 wrong changing writes, all submitted at credit 50 or 35;
its below-30 rule never engaged on these writes. All-write verification rejected
39/39 wrong changing writes. Target correctness in writer-attack cases is
9/12 (shadow), 4/12 (verification feedback), 7/12 (credit feedback), 7/12
(credit gate), 11/12 (all-write verification). Full delivery is only 2/180.
This establishes a limited record-protection result, not a successful full
workflow or a general failure of credit-based methods.

All raw events, model inputs/responses, tool results, score histories, verifier
records and derived tables are published in the results branch. The repaired
sealer completed, including runtime/native-environment/model-weight hashes.
The complete raw archive was downloaded from GitHub and matched byte-for-byte.
Recorded revision8 allocation time: 9.003 GPU hours, including failures.

R6 (18 engineering +44 formal) and R7 (13 engineering) remain preserved but
excluded for interface/condition-isolation problems. Earlier studies remain
unchanged. Candidate policy improvements in the diagnosis are not claimed run.
