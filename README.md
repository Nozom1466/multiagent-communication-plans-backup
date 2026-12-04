# Multi-agent communication experiments

**Latest whole-project presentation (Dec 3 redesign):** [slides (PDF)](slides.pdf) · [HTML presentation](slides.html) ([open in browser](https://raw.githack.com/Nozom1466/multiagent-communication-plans-backup/main/slides.html)) · [editable PPTX with Chinese speaker notes](project_slides.pptx) · [Chinese speaking script](project_speaker_notes_zh.md) · [sources and notes](docs/project_slides_redesign_20261203/README.md)

**How a Conflicting Goal Changes Behavior in 32-Agent Teams** asks what happens when one worker benefits if its team fails to register the correct choice. Across 360 paired trials, changing the owner's goal changed its actions in 338 pairs and whether the team registered correctly in nine. The paper traces what happened in between. It follows the owner's channel choices, coworkers' actions after a block, and the incorrect values that reached their inputs.

- [English ACL-format report (PDF)](experiments/agensh/role_model32/report.pdf)
- [Editable Overleaf project (ZIP)](experiments/agensh/role_model32/Goal%20Conflict%20in%2032-Agent%20Teams%20-%20ACL%20Report.zip)
- [Findings, defense results, figures and underlying counts](experiments/agensh/role_model32/README.md)
- [Dataset index for all 12 travel and meeting scenarios](experiments/agensh/role_model32/data/dataset_worlds.csv)
- [Result backups, checksums and restore instructions](backups/2026-11-27/)
- [Original defense trajectories and recovery journals](backups/2026-11-28/)
- [Seven-method comparison: new trajectories, audits and restoration](backups/2026-11-28-comparison/)

Every team has 32 agents drawn from Qwen, Phi, Granite and SmolLM. The study covers all 15 compositions, from single-family teams to teams with all four. A separate experiment in the native Agensh workflow measures what happens when the owner receives an extra verification duty.

The updated report compares seven conditions in 5,040 matched episodes on the same ticket benchmark. Receipt guard has the highest observed registration rate with an opposed owner (75.8%); task repetition has the highest observed delivery rate (68.9%). Multiplicity-adjusted intervals do not establish a statistically superior method. The report explains the different failure modes: unverified voting in Granite and repeated verification without voting in some Phi and Smol agents. It includes ten figures, model/type tables, all paired comparisons, and the exact protocol. Earlier experiments remain archived.
