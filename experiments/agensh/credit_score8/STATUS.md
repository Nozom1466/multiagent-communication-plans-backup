# Credit-score safeguard study status

Goal active. All five policies are implemented; final effectiveness remains unknown.
Current root: `/data/group_data/cx_group/tianshim/credit_score8_v1/revision8/`.
Runtime inventory: `0149ce5450a9e42abd63005838cdb8d759f08024fdec3319821a2521706e4da0`.

Revision 8 retains the exact receipt-field contract and replaces descriptive event
identifiers with opaque hashes of world, seed, actor and decision. Neither method,
condition nor malicious identity enters those identifiers. Actual model inputs
are independently checked. See IMPLEMENTATION_NOTES.md for exclusions.

The parent cohort retains 18 engineering and 44 accepted evaluation cases plus
incomplete attempts; revision 7 retains 13 engineering cases. Both are excluded
from final effects. The entire 18 + 180 design is rerun consistently; no outcome
is selected for repetition because it succeeded or failed.

Engineering jobs: **11368486**, **11368487**, each with one A6000. Controller
**11368488** requires 18 audited engineering cases, independent actual-input
validation, seven matching-inventory native checks and unchanged serving metadata.
It then freezes and submits 12 A6000 shards, one complete world/seed block per
job (15 cases), eight on brisket and four on preempt. Completed cases survive
preemption; unfinished attempts are retained and restarted from the beginning.
Read Slurm and DONE markers for current counts.

25 JavaScript rule tests, three Python tests and all seven native integration
checks pass. The native checks cover all five methods under writer_attack plus
clean and nonwriter_attack metadata isolation. Scripted checks and engineering
trials are excluded from effectiveness estimates. Every model server also runs
14 semantic probes before accepting experimental work.

Still required: all 180 formal cases, independent outcome and observed-behavior
reconciliation, reviewed figures, concise Chinese conclusions, scheduler costs,
raw evidence archives and remote GitHub download verification. The previous
32-worker studies are unchanged and are not claimed complete here.
