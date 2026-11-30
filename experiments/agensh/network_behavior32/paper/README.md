# Malicious Influence in Multi-Agent Teams

- [Read the English ACL report](interim_report.pdf)
- [Download the LaTeX source package](interim_report_source.zip)
- [Independent factual and visual review](interim_report_review.json)
- [Full-study evidence requirements](RESULTS_EVIDENCE_MAP.md)

The current **ten-page, two-column interim report** follows Abstract, Introduction, Dataset and Experimental Setting, Findings, Earlier Safeguards and Next Designs, and Conclusion. The appendix includes model/network breakdowns and observed obstruction coverage.

The new matched comparison uses the same 930 episodes and fixed identity pools for both full trajectories and first choices after own-goal obstruction. It distinguishes raw selected-choice counts from equal-base action shares. Full-trajectory shared-post trends do not carry over directly to the conditional post-obstruction choices, and the model-specific directions vary. The environmental analysis separately tracks actual receipt of wrong task records and immediate recipient actions.

Earlier selection-update defense experiments remain reported as historical results. Confirmation reduces wrong targets but causes many missing targets and does not improve delivery; it is not an overall winning defense. Two new proposals—source/version checks at use and selective conflict verification—are explicitly not implemented or evaluated.

These comparisons use separate fixed populations and cannot be added as independent observations. The full 12,060-episode study remains unfinished; K=3 lacks support in the current snapshots. No model safety ranking is established. A complete local source ZIP is provided; this does not claim an Overleaf upload.

Compile the extracted source with `pdflatex paper`, `bibtex paper`, and repeated `pdflatex paper` until references settle. The package contains the LaTeX, ACL style, figures, source tables, build manifest, and review evidence. The builder `build_interim_paper.py` binds the fixed scientific inputs without changing the full-study acceptance gate.
