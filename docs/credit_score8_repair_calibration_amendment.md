# Shorter calibration requested by the user

On December 3, 2026, before any formal evaluation was submitted, the user
requested fewer calibration runs. Engineering stopped at **22 accepted cases**.
All accepted cases were retained, including unsuccessful task outcomes. The
eight unfinished registered cases are retired from the readiness requirement;
their existing partial traces are preserved, not treated as completed episodes.

The retained set includes all five methods in both engineering domains under
clean and writer-attack conditions (20 cases), plus two already completed
nonwriter-attack cases. The 15 native scripted integration cases additionally
cover every method and all three conditions. All 22 model cases passed the
independent input/trajectory validation before promotion.

The original manifest and runtime remain unchanged. A separate, frozen
`operations/engineering_scope_amendment.json` lists every retained and retired
case and the retained evidence hashes. No task-effect threshold was used to
select the retained set. Formal evaluation remains **180 episodes**, with the
same methods, fixtures, seeds, sampling and agent count as registered.

The two engineering allocations were deliberately cancelled to free capacity.
Their cancellation is recorded as a user-requested early stop, not an
infrastructure failure or a reason to rerun accepted cases.
