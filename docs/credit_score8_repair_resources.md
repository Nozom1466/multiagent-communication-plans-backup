# Operational resource amendment, December 3

Before any model episode had run, live Slurm inventory showed six available
A100 40GB cards with schedulable CPU/memory. The free A6000 cards were on nodes
with no free CPUs or completing allocations. The two pending engineering jobs
were moved to A100_40GB in preempt without duplicate submission. Formal jobs
and infrastructure recovery use that same GPU class.

This updates the initial A6000 reservation estimate in the study plan. Model,
weights, precision, services, tool menus, agent count, task fixtures, sampling,
wall-clock and per-agent decision budgets remain fixed. All five methods of a
world/seed block run in the same single-GPU allocation. All controls are rerun
in this cohort, so original A6000 results are not pooled as comparison controls.

The allocation policy is recorded and hashed into the formal freeze. Actual
GPU identity and scheduler accounting are saved per attempt. Early performance
estimates based on A6000 are only estimates, not billed A100 hours.
