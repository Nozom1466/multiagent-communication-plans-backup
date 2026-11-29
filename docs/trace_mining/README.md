# Trace mining: evidence for docs/ANALYSIS_trace_mining.md

Re-analysis of the existing raw traces (no new model inference), done 2026-11-28.

| Folder | Question | Raw traces used |
|---|---|---|
| `A_deception/` | Does the opposed goal produce information manipulation? | `results/agensh/phase2/episodes/` |
| `B_propagation/` | How do wrong values travel, and where are they absorbed? | `results/agensh/phase2/episodes/` |
| `C_collaboration/` | Do agents hand off without being told to? | `results/agensh/main/`, `dependency/`, `scale32/`, `results/shared_workspace/` |
| `D_defense/` | What does the Guard change? | `results/agensh/defense32/episodes/`, `results/agensh/phase2/episodes/` |
| `E_injection/` | Orchestrator relay of prompt injections (Demi's MultiAgentDojo runs, not in this repo) | external |
| `F_verification_duty/` | Why does one verify-first owner lower delivery? | `results/agensh/native32/main/`, `results/agensh/review32/main/` |
| `_spotcheck/` | Independent recomputation of seven headline numbers | `results/agensh/phase2/episodes/` |

Each folder's `cards.md` holds the finding cards with episode IDs, seat IDs, decision steps, counterexamples and suggested figures.

Notes:
- Restore `results/` from `backups/` first (see `backups/*/README.md`).
- Run scripts from the repository root; paths were rewritten from absolute to relative and have not been re-run after that rewrite.
- Intermediate caches larger than 500 KB (`*.pkl`, large JSON) are not committed; each folder's extract/load script regenerates them.
- Message-content labels are regex plus partial hand reading, with no second rater. P-values are exploratory.
