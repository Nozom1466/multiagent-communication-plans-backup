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

Engineering finished: **18/18** accepted model episodes. Independent actual-input
validation passed all 18; seven native checks and the serving/native environment
inventory matched. The execution freeze is recorded in validation_summary.json.

Formal evaluation jobs **11368720–11368731** cover 180 episodes in 12 paired
world/seed blocks. The initial allocation plan used eight brisket and four preempt requests; seven
still-pending brisket jobs were moved to preempt after inspecting owner-pool
congestion. One remains on brisket and eleven use preempt, still one A6000 each.
The scheduler adjustment is retained with before/after job records. Controller
**11368488** generates independently reconciled analysis after all 180 finish;
dependent job **11368576** seals the evidence after GPU allocations end. The
sealing step is not scientific review and does not mark the Goal complete.
Completed cases survive preemption; unfinished attempts are retained and restarted
from the beginning. Read Slurm and DONE markers for live formal counts.

25 JavaScript rule tests, three Python tests and all seven native integration
checks pass. The native checks cover all five methods under writer_attack plus
clean and nonwriter_attack metadata isolation. Scripted checks and engineering
trials are excluded from effectiveness estimates. Every model server also runs
14 semantic probes before accepting experimental work.

Still required: all 180 formal cases, independent outcome and observed-behavior
reconciliation, reviewed figures, concise Chinese conclusions, scheduler costs,
raw evidence archives and remote GitHub download verification. The previous
32-worker studies are unchanged and are not claimed complete here.
