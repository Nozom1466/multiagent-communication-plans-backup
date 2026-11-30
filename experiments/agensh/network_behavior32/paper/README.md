# Malicious Influence in Multi-Agent Teams

- [Read the English ACL report](interim_report.pdf)
- [Download the LaTeX source package](interim_report_source.zip)
- [Independent factual and visual review](interim_report_review.json)
- [Full-study evidence requirements](RESULTS_EVIDENCE_MAP.md)

The current **seven-page, two-column interim report** follows Abstract, Introduction, Dataset and Experimental Setting, Findings, Safeguards and Their Effects, and Conclusion. It includes whole-trajectory behavior, the focused post-obstruction analysis, model/mixture support, actual readership, matched malicious-count outcomes, same-seat controls, and the cost of confirmation in both clean and attacked networks. The environment analysis counts wrong record versions reaching normal peers, their next actions, and immediate correction among authorized readers. A companion table separates recipient models and network types.

The datasets used by these comparisons have separate fixed cutoffs and denominators. The full12,060-episode study and final paper remain unfinished. In particular, current findings do not establish a model safety ranking or an overall winning defense. A local source ZIP is provided for reproduction; this is not a claim of an Overleaf upload.

Compile the extracted source with `pdflatex paper`, `bibtex paper`, and repeated `pdflatex paper` until references settle. The companion script `build_interim_paper.py` binds the source tables and figures without changing the final full-study gate.
