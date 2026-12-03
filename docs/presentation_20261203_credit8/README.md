# December 3: blocked agents and credit safeguards

This is the **new December 3 presentation**, with completed 8-agent credit-safeguard and repair experiments.

- [View the slides (PDF)](credit8_results_20261203.pdf)
- [Download the editable PowerPoint, including Chinese speaker notes](credit8_results_20261203.pptx)
- [Read the Chinese speaking script](speaker_notes_zh.md)
- [Inspect chart counts and denominators](chart_data.json)
- [Inspect source files and hashes](source/manifest.json)

The ten slides cover the research question, dataset and setting, initial performance, two trajectory findings, the corresponding safeguard changes, the repair comparison, remaining workflow failures, and conclusions. The deck uses Arial on white, pastel charts, no arrows or shadows, and a page number only in the footer. Authors: Tianshi Ming, Ruohan Wang, Yixiong Fang.

## What the evidence supports

All runs in this deck use Qwen3-4B-Instruct-2507 and eight agents. Six AgentDojo-derived templates (four travel, two workplace), two seeds, three attack conditions, and five methods give 180 formal episodes **per comparison batch**. Each batch has its own controls; the original and repair batches are not pooled. Their 18 and 22 engineering episodes are excluded.

- Original credit-threshold policy: all 15 wrong value-changing writes committed before credit fell below the threshold. Two normal record maintainers observed both the damage and the attacker's low score but did not save a correction.
- Following an observed goal reversal, both normal and malicious C maintainers sometimes inspect or communicate instead of writing the record. These are small, conditional samples, not causal estimates of role or method effects.
- Repair batch, writer attack: the evidence gate plus status notice achieved **12/12 correct target records and 0/43 harmful changes committed**, matching the check-every-write baseline on target correctness. Gate-only achieved 8/12 correct, with four missing records.
- Across all 36 episodes for the new method, complete business delivery remained **0/36**. Protection of a target field is not end-to-end task success. The status-notice benefit concerns filling missing records; this batch does not demonstrate recovery after committed corruption.

This is not the November 30 deck. It does not claim to complete the earlier 32-agent, four-brand or mixed-brand study. Statistical limits, denominators, role/job confounding, and interpretation of each figure are included in the Chinese notes.

## Source reports

- [Original study and diagnosis](https://github.com/Nozom1466/multiagent-communication-plans-backup/tree/results/credit-score8-r8-20261203/reports/credit8_20261203)
- [Repair study and paired comparison](https://github.com/Nozom1466/multiagent-communication-plans-backup/tree/results/credit-score8-repair-20261203/reports/credit8_repair_20261203)

Chart CSV inputs are copied into `source/` with SHA-256 hashes and original paths. The source report branches retain the episode analyses, audits and raw-trajectory delivery records.

## Rebuild

Run `build_slides.py` with Python, python-pptx and matplotlib. It regenerates the editable PPTX, five figures (PNG and PDF), chart data and Chinese notes from the CSV inputs. The script registers Arial from the existing BABEL presentation font directory. Export the PPTX to PDF with LibreOffice or PowerPoint. `validation.json` records the delivered PDF/PPTX checks; `rendered/` contains previews of all ten PDF pages.
