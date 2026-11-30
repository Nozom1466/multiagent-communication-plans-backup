# How Malicious Agents Influence Multi-Agent Teams

10 slides; English text and Chinese speaker notes. Authors: **Tianshi Ming, Ruohan Wang, Yixiong Fang**. White background, Arial, pastel colors, no shadows or arrows.

- [View PDF](agent_network_brief.pdf)
- [Download PowerPoint](agent_network_brief.pptx?raw=1)
- [中文完整讲稿](../chinese_speaking_script.md) · [PDF](../chinese_speaking_script.pdf) · [Word](../chinese_speaking_script.docx?raw=1)
- [All slides](slide_overview.png)

## Slides

1. Cover
2. Topic
3. Dataset and setting
4. Performance: target correctness and complete task success
5. Finding 1: whole-trajectory and post-obstruction choices
6. Finding 2: the same agent identities across malicious counts
7. Finding 2, continued: post-obstruction choices in the same episodes
8. Finding 3: model and network-type differences
9. Possible safeguards: verify shared claims before acting
10. Possible safeguards: selectively check conflicting updates

The two safeguards are future proposals, not evaluated defenses. The first cites Findings 1 and 2; the second cites Findings 2 and 3. Historical defense experiments remain archived and are not displayed.

## Evidence and sample units

| Comparison | Fixed observed support | Unit |
|---|---|---|
| Performance | 186 five-arm blocks, 126 bases, 930 episodes | Average repetitions within base, then equal bases; target correctness and strict delivery are separate outcomes |
| Whole-trajectory behavior (Finding 1) | 391 episodes; 12,121 normal and 391 malicious agent-episodes | Equal active-agent action shares; n counts agent-episodes |
| First post-obstruction choice (Findings 1 and 3) | Separate 382 episodes; 4,436 normal and 29 malicious choices | One selected next choice per eligible agent-episode; n counts choices |
| Same identities, whole trajectories (Finding 2) | The same 930 episodes as Performance | 24 always-normal identities and one consistently malicious identity per block |
| Same identity pools, post-obstruction (Finding 2 continued) | The same 930 episodes; normal n=1,534–2,380, malicious n=17–32 | First choice after current own-goal obstruction; within-episode means, within-base repeats, then equal supported bases |

The performance page uses different vertical scales: 0–100% for target correctness and 0–1% for strict delivery. Target correctness is 99.6%, 94.0%, 87.3%, 78.6%, and 60.7% across m=0,1,2,4,8; strict delivery is 0.0%, 0.8%, 0.4%, 0.4%, and 0.0%. No target is missing in this matched subset. A correct target does not establish successful completion of the full workflow; the low clean baseline prevents attributing every failure to malicious members.

Every episode has 32 agents. K counts model brands. The figures cover Qwen3-4B, Phi-3.5-mini, Granite3.3-2B, and SmolLM3-3B in the observed K=1,2,4 groups. K=3 remains unsupported. Partial coverage does not support safety rankings.

The post-obstruction density chart has one horizontal bar per malicious-count condition. n counts selected choices and bases counts supported configurations. Percentages average bases equally, so n is not their direct denominator. Fixed identity pools do not imply identical obstructed subsets. Malicious m=0 is NA, not zero behavior. Whole trajectories and conditional next choices are different units; a change in share does not establish an absolute increase, repair intent, collusion, or causation.

Shared notes/cards and task records both reside in the environment. Notes/cards contain coordination statements; records hold workflow data. A task call without a record change can be refused or repeat an existing value. Reading, waiting, and ending are distinct choices.

The full 12,060-episode study remains active. Previous nine-page manifests and renders are preserved under `previous-nine-page-provenance`; they do not describe the current slide order. Current sources are bound by `performance_order_manifest.json`, `final_delivery_receipt.json`, and the independent performance checks.
