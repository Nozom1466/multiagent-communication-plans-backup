# Active 32-agent study: runtime v3

This is the separately frozen runtime for the same 12,060-case study and its
80-case pilot. Every formal case has 32 agents. Normal and malicious goals,
four model families, all fifteen compositions, density conditions, prompts,
tools, seeds, allocations and the 900-second episode budget are unchanged.

The model HTTP client now respects the remaining episode budget without an
additional 300-second header timeout. It makes one request without retrying.
Native service requests keep their existing implementation. All conditions
are rerun under v3; superseded v2 observations are retained separately.

Active entry points are `main_run.py`, `main_submit.py`, `watch.py` and their
worker scripts. Results live in `results/agensh/network_behavior32/main-v3`,
which points to group storage. `analyze_run.py`, `environment_run.py` and
`post_obstruction_run.py` analyze this version; `build_paper.py` requires the
complete matching galleries before producing a final paper.

The copied `program/`, calibration, native-smoke and legacy submission helpers
preserve earlier implementation context. Their historical output paths were
not repointed, and they are not entry points for this v3 execution.

Runtime and analysis files named by their source manifests are fixed. Changes
require a separately recorded version; do not patch a running cohort or pool
different runtime versions. See the [execution status](../../experiments/agensh/network_behavior32/STATUS.md)
for actual jobs and source fingerprints, and the [plain-language brief](../../docs/brief_report/README.md)
for the research question.
