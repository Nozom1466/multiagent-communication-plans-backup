# Whole-project presentation scope

User clarification on December 3: present the entire multi-agent network safety project. Credit scoring is the final safeguard component, not the subject of the whole deck.

## Required story

1. Background and motivation: complex software work and multi-stop travel require collaboration; one malicious member can influence shared information and legitimate agents.
2. Environment and data: explain Microsoft's original Agensh research question and asynchronous infrastructure, then distinguish our controlled travel/lodging/workplace adaptation from ProgramBench and the full AgentDojo benchmark.
3. Experimental setting: 32-agent behavioral study; four local open-weight models; homogeneous and heterogeneous networks, with K meaning number of model families. Distinguish registered K=1–4 from observed coverage. Explain the two goal classes, permissions, exact goal prompts, inputs, autonomous tools and asynchronous feedback. Use a concrete running example.
4. Evidence and findings: trace publication to actual input to later action to record state; analyze all four sender/recipient goal directions; show message content, purpose and observed response without calling every malicious message false or every temporal sequence causal. Retain own-goal obstruction and model/network-type analysis.
5. Safeguards: cite the findings that motivate source attribution, independent evidence checking and dynamic credit. Explain what credit changes in the agent's input, what the write gate enforces, and what the experiments actually establish. Keep 32-agent and 8-agent comparisons separate. Include earlier safeguard results in the evidence inventory.
6. Conclusions: distinguish record protection, autonomous behavior and complete workflow delivery. Do not claim the full registered study or unsupported model mixtures are complete.

## Presentation contract

English slides and Chinese speaker notes/script; concise slide text; conclusion first on each finding, then chart meaning/legend and the observation to inspect. White background, Arial, readable pastel charts, no arrows or shadows, no decorative footer. Authors: Tianshi Ming, Ruohan Wang, Yixiong Fang. Latest revision: no page limit. Use a title-only cover, cited motivation on page 2, standalone Agensh diagrams, task examples, an explicit 32-agent network, separate model-composition and malicious-count settings, visible goal prompts, and visual context/output/tool explanations. The talk has 21 main pages plus references, with a suggested 10-minute schedule split equally across three speakers. Full prompts and audit details remain in accompanying Markdown/CSV. Update root `slides.pdf` on main only after PDF review. Preserve the separate credit-only deck.

## Evidence cohorts

- Latest available extracted 32-agent snapshot: 5,881 accepted episodes out of 12,060 registered across stages; 3,149 undefended main episodes in ten observed compositions (K=1,2,4). K=3 is not supported in this snapshot. Newly calculated summaries use this fixed source, not a claim that all experiments have finished.
- Prior detailed content study: 1,332 undefended episodes in six compositions; retain its identity when quoting its audited text findings. Do not pool its estimates with the new snapshot.
- Recomputed content sample: two episodes per observed composition and m=2,4,8, selected by a fixed hash (60 episodes). Four-direction message analysis is labeled as a sample and raw hashes are retained.
- Controlled trust probes and 32-agent safeguards: separate existing experiments documented in `docs/trace_mining/G_v3_content/`.
- Credit safeguard: original and repair 8-agent Qwen batches have separate controls; each contains 180 formal episodes. Calibration excluded.

## Revision audit

- Rechecked Agensh Figures 2–4 before redrawing the architecture. Motivation cites Magentic-One and Prompt Infection; task adaptation cites AgentDojo and the actual MultiAgentDojo data source.
- Corrected staffing: A/C/E/Q/H are 5–6 each, summing to 29; request owner 1 and recovery operators 2 make 32. Counts depend on world and seed. The previous fixed-six/five account was incorrect; this correction does not change the existing behavior estimates, which use executed roster authority.
- Model rosters use explicit counts, not colored dots: homogeneous 32 of one model; two-brand example 16+16; four-brand 8+8+8+8. K=3 remains missing in the data.
- Tool names and functions are visible, but JSON schemas, serialization and serving configuration are omitted from the talk.
