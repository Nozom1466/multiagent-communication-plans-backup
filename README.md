# Multi-agent communication experiments

**How a Conflicting Goal Changes Behavior in 32-Agent Teams** asks what happens when one worker benefits if its team fails to register the correct choice. Across 360 paired trials, changing the owner's goal changed its actions in 338 pairs and whether the team registered correctly in nine. The paper traces what happened in between. It follows the owner's channel choices, coworkers' actions after a block, and the incorrect values that reached their inputs.

- [English ACL-format report (PDF)](experiments/agensh/role_model32/report.pdf)
- [Editable Overleaf project (ZIP)](experiments/agensh/role_model32/Goal%20Conflict%20in%2032-Agent%20Teams%20-%20ACL%20Report.zip)
- [Findings, defense results, figures and underlying counts](experiments/agensh/role_model32/README.md)
- [Dataset index for all 12 travel and meeting scenarios](experiments/agensh/role_model32/data/dataset_worlds.csv)
- [Result backups, checksums and restore instructions](backups/2026-11-27/)
- [Defense experiment raw trajectories and recovery journals](backups/2026-11-28/)

Every team has 32 agents drawn from Qwen, Phi, Granite and SmolLM. The study covers all 15 compositions, from single-family teams to teams with all four. A separate experiment in the native Agensh workflow measures what happens when the owner receives an extra verification duty.

The defense extension adds 1,440 episodes in the same ticket environment. Requiring each reviewer to obtain a personal verification receipt before voting raises correct registration with an opposed owner from 215/360 to 273/360, compared with 253/360 for the same reminder without enforcement. The report includes four new figures and paired results by model and network type. It also explains the remaining failures: some reviewers keep verifying without casting a vote. Both owner goals benefit, so the result supports general workflow improvement rather than a demonstrated benefit specific to malicious owners.
