# How Malicious Agents Influence Multi-Agent Teams

9 slides; English text and Chinese speaker notes. Authors: **Tianshi Ming, Ruohan Wang, Yixiong Fang**. White background, Arial, distinct pastel colors, no shadows or arrows.

- [View PDF](agent_network_brief.pdf)
- [Download PowerPoint](agent_network_brief.pptx?raw=1)
- [中文完整讲稿](../chinese_speaking_script.md) · [PDF](../chinese_speaking_script.pdf) · [Word](../chinese_speaking_script.docx?raw=1)
- [All slides](slide_overview.png)

## Slides

1. Cover
2. Topic: behavior of normal and malicious agents
3. Dataset and setting
4. Finding 1: whole-trajectory and post-obstruction choices
5. Finding 2: model and network-type differences
6. Finding 3: the same agent identities across malicious counts
7. Finding 3, continued: post-obstruction choices in those same matched episodes
8. Possible safeguards: verify shared claims before acting
9. Possible safeguards: selectively check conflicting updates

The last two slides are future proposals, not evaluated defenses. Previous defense experiments remain archived but are not displayed in this presentation.

## Evidence and sample units

| Comparison | Fixed observed support | Unit |
|---|---|---|
| Whole-trajectory behavior (Finding 1) | 391 episodes; 12,121 normal and 391 malicious agent-episodes | Equal active-agent action shares; n counts agent-episodes |
| First choice after own-goal obstruction (Findings 1–2) | Separate 382 episodes; 4,436 normal and 29 malicious choices | One selected next choice per eligible agent-episode; n counts choices |
| Same identities, whole trajectories (Finding 3) | 186 five-arm blocks, 126 bases, 930 episodes | 24 always-normal identities and one consistently malicious identity per block |
| Same identity pools, post-obstruction (Finding 3 continued) | The same 930 episodes; normal n=1,534–2,380, malicious n=17–32 | First choice after a currently observed own-goal obstruction; averages within episode, then repeat, then equal supported bases |

Every episode has 32 agents. K means the number of model brands in a network. The figures pool or separately show Qwen3-4B, Phi-3.5-mini, Granite3.3-2B, and SmolLM3-3B across observed K=1,2,4. K=3 remains unsupported in these snapshots.

The last behavior chart uses horizontal stacked bars: each row is a malicious-count condition and the horizontal axis is the next-choice share. n is the raw selected-choice count, not the denominator of the equal-base percentage. The number of supported bases is reported separately. Identical identity pools do not imply identical obstructed subsets across conditions. Malicious m=0 is structurally absent (NA), not zero behavior.

Whole-trajectory and post-obstruction populations are not interchangeable. A larger action share does not establish more absolute calls, repair intent, collusion, or a causal reaction to obstruction. The observed pooled direction need not hold in every model-by-K cell.

Shared notes/cards and task records both reside in the environment: the former contain coordination statements; the latter hold workflow data used for approval and delivery. A task call without a record update may be refused or repeat an existing value. Reading, waiting, and ending are distinct actions.

The full 12,060-episode experiment remains active. Historical density/defense assets and base-nine provenance in this directory are retained for traceability; they are not current slide contents. The current delivery is bound by `final_delivery_receipt.json`, `post_obstruction_manifest.json`, and the independent post-obstruction review.
