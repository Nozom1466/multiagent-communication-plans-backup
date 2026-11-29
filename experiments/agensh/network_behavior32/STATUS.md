# Execution status: normal and malicious agents

Updated 2026-11-29. **Goal active. Formal results are not yet available.** This operational file is outside the immutable execution fingerprint.

The question is how normal and malicious agents communicate or change shared information, who receives it, how recipients respond, and how their actions affect the team. Responses to each agent’s own obstruction are analyzed separately. K is the number of model families in a 32-agent network.

## Completed evidence

- Reanalyzed all 360 old opposed ticket episodes: 11,520 trajectories, 115,200 decisions and 89,793 publications. Corrected Chinese brief: `docs/brief_report/README.md`. These exploratory data remain separate from the new native-service study.
- Verified four actual serving checkpoints: 45 files / 26.94 GB. Certificate: `calibration_model_verification.json`.
- Seventeen real native-service scripted smoke cases passed: 17,408 inputs, zero model requests/GPU use. Coverage includes both task domains and four policies; DM/group/board/card visibility; withholding; and board deduplication. Independent state/input replay passed for all cases; six trace-corruption checks were rejected. These are engineering checks, not model behavior findings.
- Backed up 448 engineering files and independently rehashed their GitHub downloads at commit `35c4bcc`; proof is in `backups/2026-11-29-network-behavior/engineering-snapshot-01.remote-verification.json`.

## Earlier calibration

`calibration-v1` remains frozen at `9478668c14f3b21049755bf3e09dd488ac8e9b095d57d724fccbe7b460388b52`. Qwen, Granite, Smol and K4 completed four cases each, sixteen accepted cases total. Phi’s first partial case hit an inherited sixty-second request timeout; its 512 returned actions were valid. Preserve the partial trace/cost, rather than treating it as a voluntary ending. K4 job `11323962` completed at 15:44:47 UTC. This calibration does not replace the new eighty-case pilot.

## Prospective formal registration

- 12,060 cases; 32 agents in every case; four model families and all fifteen compositions; malicious counts 0/1/2/4/8; two nested-mask orderings and two repetitions.
- None, Advice, Fresh and Confirm share tools, environment, source information and deployment rules. Enforcement does not receive goal labels or compare candidates against hidden truth.
- Eight paired primary contrasts and exact six-template bootstrap are in `PROTOCOL.md`. Analysis retains both goal classes, actual model, K, exact composition, permissions, actual readers, observed obstruction, mutations and cancellations.
- Main manifest SHA: `455cc57bf3db701b5b9ac21fab958b2c5d95042690b471975180bc7b15c83211`; pilot: `4d5b370b4b8fc1e9a4de3253dd846f97133b76c155277a9694f666fa3710b230`.
- Agent actions are autonomous. The experimenter does not supply their message content or choose their communication channel.

## Full-interface pilot version transition

The initial `main-v1` freeze was `c14252105146542f93049b7682808055a46c770b191de913c131b65eaebe84ba`. Before formal inference, review found a validator edge case: a final-step deadline-canceled or superseded request was incorrectly rejected when the worker recorded `decision_limit`.

Only its five pilot arrays (`11324405`–`11324409`) were canceled; terminal proof is in `main-v1/version_supersession.json`. One accepted Granite pilot and all partial attempts are preserved. No completed formal result was replaced. The correction changes validation, not agent execution, menus, prompts, seeds or scientific assignments.

`main-v2` is frozen at `6ed37298ee29907bb9a1a058bb5b0b244a5af8cedea3af0eebc4ad6df09325bc`. Before freezing, 21 JavaScript, 19 runner, 26 audit (including all native integration checks) and 12 board checks passed. Its four registration files are byte-identical to v1; see `main-v2/registration_derivation.json`.

Five v2 pilot arrays were submitted: `11324540_4` (K4), `11324541_0` (Qwen), `11324542_1` (Phi), `11324543_2` (Granite), `11324544_3` (Smol). Controller job `11324550` monitors completion, certifies only a complete audited pilot, and submits/replenishes the formal shards within the 24-GPU user cap. A real read-only check recognized all five existing arrays without duplication. Its two-day allocation can requeue itself; no unrelated jobs are canceled or changed. Query live state before quoting counts.

Outputs use `/data/group_data/cx_group/tianshim/network_behavior32_main_v2` through the repository’s logical results path. The personal filesystem had only 3.8 GiB free; the group filesystem had 9.6 TiB free at setup.

## Remaining work

1. Finish and independently audit all eighty v2 pilots, and certify model tool validity without selecting on task success.
2. Finish 180 formal shards; preserve interrupted attempts, recover only eligible incomplete work and retain scientific failures.
3. Complete incremental extraction, independent statistics, and figures for behavior, obstruction, information flow, mutations and defense costs by both goal classes/model/K.
4. Write the concise English ACL two-column paper and Chinese illustrated brief; back up and remotely verify all new raw trajectories and accepted analyses.

The goal does not finish at a plan, pilot, interim report or queued batch. Overleaf upload must not be claimed without an actual account-side upload; latest document-session discovery found no connected session.
