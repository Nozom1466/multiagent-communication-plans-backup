# Credit-score safeguard implementation

2026-12-02 America/New_York: Goal active; implementing and running the authorized eight-worker study. No model-effectiveness results yet.

- Registered plan: 18 engineering episodes; 108 main and 72 extension evaluation episodes.
- Implemented: eight-worker roles, five policies and prompts; restricted evidence adapter; local text extractor; score ledger; native async episode integration; separate result storage and independent Python replay audit.
- Passed: 18 rule tests plus two registration tests, all five policies in full native-service scripted plumbing episodes, and rejection of intentionally corrupted outcome files. Scripted episodes are not scientific data.
- Model engineering submitted: Slurm 11366769 (TR1-w01, nine cases) and 11366770 (WS1-w01, nine cases), one A6000 GPU each on brisket/brisket_qos, eight CPUs and 48 GB RAM, three-hour allocations with own-job preemption/requeue handling.
- Outputs: /data/group_data/cx_group/tianshim/credit_score8_v1/. Prior 32-worker results remain separate.
- Remaining: inspect real-model engineering runs, validate extraction coverage and all guard/async edge cases, freeze runtime, execute 180 paired evaluations, derive behavioral/effectiveness/cost tables and figures, publish report and raw evidence backup.

Engineering revision 2: real-model trial revealed bad extractor offsets/source identifiers. Original attempts retained in engineering_revision1_unconstrained_extractor; they are excluded from the final engineering cohort. The extractor now uses constrained source names and exact precomputed literal-span tuples. Jobs 11366769/11366770 requeued once and will execute the revised code. No final effectiveness claim yet.

Engineering revision 3: separate current-state assertions from legitimate requests for future workflow progress. Literal spans remain constrained; all five scripted plumbing policies passed at revision 2. Add 14 actual-model semantic probes before any new episode. Previous revision-2 attempts are retained under engineering_revision2_anchored_extractor and excluded from the final cohort. The same two Slurm jobs were held for revision and released; current state must be read from squeue.
