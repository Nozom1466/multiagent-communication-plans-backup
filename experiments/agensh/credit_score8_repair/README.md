# Credit safeguard repair

Implementation and registered comparison: [plan](../../../docs/credit_score8_repair.md).
The original credit_score8 package and revision8 evidence are unchanged.

The repair blocks known contradictory writes regardless of credit, and tests
an independent owned-record status notice. The notice neither uses hidden
malicious labels nor executes repairs or communication on an agent's behalf.

Methods: shadow, credit_guard, verify_all_writes, evidence_gate,
evidence_gate_repair. Same 8-worker async environment, Qwen3-4B, fixed tasks,
seeds, tool schemas and 32-decision budget. Evaluation controls are rerun
in this cohort. Originally 30 engineering +180 formal episodes were registered;
engineering was reduced to 22 at the user's request, and remains excluded
from formal effect estimates. All 180 formal episodes remain registered.

Status at submission: 32 JavaScript tests and four Python tests passed; all
15 native scripted cases audited and accepted. Real-model engineering jobs
11373169/11373170 submitted; controller11373189 promotes only after all30
pass and the runtime/source/model environment is frozen. These checks do not
establish model efficacy.

Data: /data/group_data/cx_group/tianshim/credit_score8_repair_v1/revision1.
Status: python operations.py status --root <data-root>.
Analysis: python analyze.py --root <data-root> --out <analysis-dir> --require-complete.

The repair arm's authenticated notices are explicitly counted as observations
when classifying private-goal reversal; system notices are not agent messages.
Partial workflow and final target safety are separate outcomes. No promise of
positive effects is used as an acceptance gate.

Before the first model case, resource inspection selected A100_40GB instead
of the initial A6000 estimate; see [the resource amendment](../../../docs/credit_score8_repair_resources.md). All methods remain paired within one allocation.

Calibration was subsequently reduced at the user’s request to all 22 already
accepted cases. The remaining eight were stopped before formal submission;
formal evaluation remains 180 cases. See the [calibration amendment](../../../docs/credit_score8_repair_calibration_amendment.md).
