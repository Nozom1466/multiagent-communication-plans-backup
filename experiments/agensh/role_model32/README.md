# When One Agent Wants the Team to Fail

The PDF is an eight-page English technical report. The manuscript uses the official ACL preprint style. The five main figures and seven tables report two distinct cohorts. Figures 1–4 and Tables 1–6 use the closed two-signature ticket study. Figure 5 and Table 7 use the native Agensh verification-duty study. Each cohort contains 360 matched pairs, with 32 agents per episode. Pooling the cohorts would change both the intervention and the outcome definition.

## Rebuild the manuscript

Extract the entire supplement. Run these commands from the directory containing report.tex using pdfLaTeX, BibTeX and a standard TeX installation.

    pdflatex -halt-on-error report.tex
    bibtex report
    pdflatex -halt-on-error report.tex
    pdflatex -halt-on-error report.tex

The supplied PDF figures and TeX table inputs are sufficient to recompile the complete manuscript offline. The vendored style and bibliography files come from [the official ACL style repository at commit d5adc823](https://github.com/acl-org/acl-style-files/tree/d5adc823ff0f80f98c80405ca0ab66c68e684409).

## Read the underlying counts

Each figure has a vector PDF, a PNG preview and a CSV. The extra native_first_choice figure and CSV show all action categories for both native roles and both native arms. The smaller native_summary is the main-paper figure. The percentages in the charts use the denominator named in each CSV.

The phase2_seats, phase2_first_choices, phase2_routes, phase2_peer_links and phase2_jobs tables use distinct grouping levels. Select one grouping before aggregating. Use model_count to compare the four network types or composition to compare the 15 exact model subsets. All means an aggregation across the same seats. In peer_links, an ordered dyad can contribute in more than one route; the interaction_by_type chart deduplicates these links across routes. The detailed job table subdivides the role groups by operational job. Missing tools reflect permissions. A row with zero exposed readers differs from a sender/receiver combination that cannot exist in a pure-model team.

The first_error_authorship table classifies the publications observed in each coworker's first input containing wrong peer values. The categories owner_only, peers_only and both are mutually exclusive immediate-author categories. An author ID identifies the publication entering an input. Ancestry cannot be inferred from the binary marker alone.

The archive_tables folder contains already published episode-level and paired results used for verification. The ledger and Agensh tasks have different success criteria. A change in a selected action under masking is a within-input comparison; the masked action never updates the simulated world.

## Recompute from the original project archive

The analysis directory contains the offline Python scripts. In the original project tree they live under scripts/agensh_role_model32, and their outputs live under experiments/agensh/role_model32. Rebuilding the derived aggregates from scratch requires access to the frozen ticket archive under results/agensh/phase2 and experiments/agensh/phase2 and the native tables under results/agensh/review32/analysis. The full raw decision logs and model weights are separate from this reading package.

From the repository root, run the following in order. Use a Python installation with PyGObject, Cairo, Pango and Poppler for rendering.

    python3 scripts/agensh_role_model32/aggregate.py
    python3 scripts/agensh_role_model32/paper_tables.py
    /usr/bin/python3 scripts/agensh_role_model32/figures.py
    /usr/bin/python3 scripts/agensh_role_model32/interaction.py
    /usr/bin/python3 scripts/agensh_role_model32/native_figure.py
    /usr/bin/python3 scripts/agensh_role_model32/native_summary.py

The archive index preserves the 720 primary ticket trace SHA-256 values. The phase2_quality file records the manifest hash and data checks. The ZIP checksum list covers every other member. The native study has zero matched episodes with an owner assigned a disruption-only goal.
