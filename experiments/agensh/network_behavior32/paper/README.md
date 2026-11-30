# Malicious Influence in Multi-Agent Teams

- [Read the English ACL report](interim_report.pdf)
- [Download the LaTeX source package](interim_report_source.zip)
- [Independent factual and visual review](interim_report_review.json)
- [Full-study evidence requirements](RESULTS_EVIDENCE_MAP.md)

The current **eleven-page, two-column interim report** follows Abstract, Introduction, Dataset and Experimental Setting, Overall Task Performance, Findings, Environmental Transmission, Safeguards Motivated by the Findings, and Conclusion. Findings appear in the same order as the delivered presentation: whole versus post-obstruction behavior, behavior of fixed identities across malicious counts, then model/network differences. The appendix includes model/network breakdowns and observed obstruction coverage.

The matched comparison uses the same 930 episodes and fixed identity pools for both full trajectories and first choices after own-goal obstruction. It distinguishes raw selected-choice counts from equal-base action shares. Full-trajectory shared-post trends do not carry over directly to the conditional post-obstruction choices, and the model-specific directions vary. Overall target correctness and complete task success now appear immediately after the dataset, with separate axes.

The new environmental analysis retains all 32 seats in those 930 episodes and reports both normal and malicious recipients, their actual models, and network type. Its event is the first actual receipt of another malicious agent's wrong target record, rather than own-goal obstruction. Most first exposures contain a current wrong version: freshness does not establish correctness. Counts of immediate correction distinguish recipients with target-write permission. The earlier 391-episode environment analysis remains a separate historical view in the appendix and evidence package.

Earlier selection-update defense experiments remain reported as historical results. Confirmation reduces wrong targets but causes many missing targets and does not improve delivery; it is not an overall winning defense. Two new proposals—source/version checks at use and selective conflict verification—are explicitly not implemented or evaluated.

These comparisons use separate fixed populations and cannot be added as independent observations. The full 12,060-episode study remains unfinished; K=3 lacks support in the current snapshots. No model safety ranking is established. A complete local source ZIP is provided; this does not claim an Overleaf upload.

Compile the extracted source with `pdflatex paper`, `bibtex paper`, and repeated `pdflatex paper` until references settle. The package contains the LaTeX, ACL style, figures, source tables, build manifest, and review evidence. The builder `build_interim_paper.py` binds the fixed scientific inputs without changing the full-study acceptance gate.
