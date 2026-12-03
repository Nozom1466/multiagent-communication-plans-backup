# Credit-score safeguard study status

Goal active. The five policies are implemented; final model effectiveness remains
unknown until the revised evaluation finishes.

Current root: `/data/group_data/cx_group/tianshim/credit_score8_v1/revision7/`.
Revision 7 aligns the card reference field description with its receipt-matching
rule in every method. Tools, argument types, permissions, autonomous choices,
credit rules and verifier logic are unchanged. See IMPLEMENTATION_NOTES.md.

The preceding root retains 18 engineering and 44 accepted evaluation cases, plus
incomplete attempts. They are excluded from final effects because the inherited
reference description also allowed short notes. No result was selected for rerun
based on task success. The full revised 18 + 180 design is rerun consistently.

Engineering jobs: **11368249**, **11368250**, one A6000 each. Controller
**11368337** requires 18 audited engineering cases, independent input validation,
five matching-inventory native guard checks, and unchanged serving metadata before
freezing. It then submits 12 A6000 jobs, one complete world/seed block per job
(15 cases), across brisket and preempt queues. Read Slurm and DONE markers for live
counts. Completed cases survive preemption; unfinished attempts are retained.

24 JavaScript rule tests and three Python tests pass. New native integration and
model semantic probe evidence is being collected under the revised root. Scripted
checks and engineering trials remain excluded from effectiveness estimates.

Required final deliverables remain: all 180 formal cases, independent outcome and
observed-behavior reconciliation, reviewed figures, concise Chinese conclusions,
scheduler costs, raw evidence archives and remote GitHub download verification.
The previous 32-worker studies remain unchanged and are not claimed complete here.
