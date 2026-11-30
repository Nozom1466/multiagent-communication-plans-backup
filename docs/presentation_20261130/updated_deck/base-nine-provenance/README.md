# How Malicious Agents Influence Multi-Agent Teams

9 slides; English text and Chinese speaker notes. Authors: **Tianshi Ming, Ruohan Wang, Yixiong Fang**. White background, Arial, distinct pastel colors, and no shadows. The Method page uses finding quotations and prose.

- [View PDF](agent_network_brief.pdf)
- [Download PowerPoint](agent_network_brief.pptx?raw=1)
- [Speaker notes](speaker_notes_zh.md)
- [中文完整讲稿](../chinese_speaking_script.md) · [PDF](../chinese_speaking_script.pdf) · [Word](../chinese_speaking_script.docx?raw=1)
- [All slides](slide_overview.png)

The main sequence is the research question, dataset and setting, three findings, safeguards, measured effects, and conclusion. The former single-trace finding and endpoint-error density finding have been removed from the main presentation. The new Finding 3 follows the same agent identities across malicious counts: existing malicious members post more and change task records less, while normal record changes increase. These are descriptive action shares, not evidence of repair intent or collusion.

## Evidence in this version

| Comparison | Fixed observed support | Unit |
|---|---|---|
| Whole-trajectory behavior | 391 episodes; 12,121 normal and 391 malicious agent-episodes | Equal active-agent action shares; n counts agent-episodes |
| First choice after own-goal obstruction | Separate 382 episodes; 4,436 normal and 29 malicious choices | One selected choice per eligible agent-episode; n counts choices |
| Same identities across malicious counts | 186 five-arm blocks, 126 bases, 930 episodes | 24 always-normal identities and one consistently malicious identity per block; repetitions averaged within base, then equal bases |
| Four safeguards, clean and attacked | 1,440 episodes; 180 complete eight-arm blocks | Raw episode counts, 180 per method and condition |

Finding 1 pools Qwen3-4B, Phi-3.5-mini, Granite3.3-2B, and SmolLM3-3B across the observed K=1,2,4 networks. Finding 2 separates models and network types. Finding 3 also pools the observed groups; its direction is not uniform in every model-by-K cell. K=3 remains unsupported in these fixed snapshots.

These populations are separate and cannot be added as independent samples. Shared notes/cards and task records both reside in the shared environment: the former contain coordination statements; the latter hold the workflow data used for approval and delivery. A task call without a record update may be refused or may repeat an existing value. Reading, waiting, and ending are distinct chosen actions.

The full 12,060-episode experiment remains active. [Endpoint density results](story_density.png) remain available as supplementary context, rather than a main finding.
