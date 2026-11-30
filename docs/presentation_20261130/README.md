# Research presentation: blocked agents, shared state, and defenses

**10 slides, English text and Chinese speaker notes.** White background, Arial, flat blue-gray figures. The actual exported PDF has been checked page by page.

- [View PDF](deck/agent_network_brief.pdf)
- [Download PowerPoint](deck/agent_network_brief.pptx?raw=1)
- [Chinese speaker notes](deck/speaker_notes_zh.md)
- [All ten slides](deck/rendered/contact-sheet.png)

## Presentation order

1. Research question: how normal and malicious agents choose tools after observing obstruction of their own goals.
2. Dataset: 12 authored travel/meeting worlds adapted from MultiAgentDojo / AgentDojo v1.2.2, executed in native Agensh.
3. Setting and experiments: always32 agents, four model families, all15 compositions,0/1/2/4/8 malicious agents; behavior, propagation, and mitigation comparisons.
4. First action after obstruction, separated by normal and malicious goals.
5. Pure-model comparisons, with observed sample sizes.
6. Network types K=1–4, including missing compositions.
7. A real record-change → reader-input → next-action trajectory.
8. None, Advice, Fresh, and Confirm update policies and their motivation.
9. Actual matched mitigation results, including wrong/missing records and low valid delivery.
10. Conclusions and the limits of current evidence.

## Data and conclusions

Behavior figures use **207 completed episodes**,32 agents,one malicious agent,no defense,all channels available. Snapshot: November30,2026 at00:32EST. Normal agents have2,410 observed own-goal-obstruction choices; malicious agents have20. Of those20 malicious choices,9 change a task record,2 post shared context,none send a direct message. These are first choices after an observed still-current obstacle, not whole-trajectory frequencies. Cases without an event remain in coverage. The observed model/type samples are incomplete; no final ranking is claimed.

Mitigation figures use a **separate768-episode fixed cohort**, captured November30 at01:07EST:96 matched blocks,each with four methods and both m=0/m=1,across83 base configurations. Each plotted method/network bar has96 episodes. These raw counts are distinct from the saved83-base-equal-weight estimates. Both cohorts cover7/15 compositions; neither contains K=3 evidence.

In the attacked subset,Confirm has fewer wrong target endpoints thanNone (**2 vs5**),but many more missing endpoints (**44 vs0**). CleanConfirm also has42 missing targets. Final valid delivery remains0–2/96 across methods,so fewer wrong targets do not establish a better overall defense. Independent baseline diagnosis finds94/96 cleanNone cases end before request settlement:31unfiled and63pending. This is a workflow bottleneck already present without defense; it does not prove why the required coordination failed.

The ten-slide story uses those results without changing the frozen experiments. The full12,060-case study continues. No full-study completion or causal persuasion claim is made.

## Inspectable evidence

- [Behavior values](deck/chart_values.csv) and [fixed behavior snapshot](interim_data/snapshot_20261130T053232Z/INTERIM_NOTES.md)
- [Mitigation plot values](deck/defense_chart_values.csv) and [matched method summary](interim_defense/README.md)
- [Baseline delivery diagnosis](interim_defense/delivery_diagnostic/README.md)
- [Independent slide review](deck/independent_visual_review.json)
- [Full fixed mitigation input backup](../../backups/2026-11-29-network-behavior/large-engineering-evidence-17.inventory.json)
- [Ten-slide scheduled-refresh record](review/research-narrative/scheduled-refresh-launch/verified.json)

Tomorrow's scheduled producer refreshes behavior data and preserves the fixed mitigation cohort with its own explicit timestamp. It does not silently relabel the mitigation data as newly collected. The final full-cohort paper retains its original completion gates.
