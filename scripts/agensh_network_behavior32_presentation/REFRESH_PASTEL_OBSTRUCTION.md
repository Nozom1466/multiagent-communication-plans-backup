# Candidate refresh: behavior, own-obstruction density, and untested safeguards

This candidate is separate from all previous scheduled operators. Do not deploy
it or withdraw an existing job until source review and the actual fresh-data
preflight pass. The unchanged requested start is December 1, 2026 at 06:00
America/New_York (11:00 UTC, epoch 1796122800). Desired delivery is 07:00 EST.
A late run reports actual current counts, never projects backwards.

The final nine pages are Cover, Topic, Dataset/setting, Finding 1, Finding 2,
Finding 3 whole-trajectory behavior, Finding 3 post-obstruction choice, and two
**possible safeguards**. The safeguards are not implemented or evaluated. The
historical Method/Results/Conclusion pages are removed. Historical four-method
inputs remain authenticated in the preserved intermediate and are not evidence
that the new proposals work. The cover explicitly states this scope in Chinese
notes and its visible subtitle.

The operator creates fresh post-obstruction, defense, and whole/density snapshots;
then derives both whole-role and post-role matched-density tables from that exact
whole manifest. No repeated live selection is made for the second density view.
Every actual per-model/K support cell remains bound. Conditional first-current
choice rates are not causal effects of obstruction or paired identical-event
samples. Missing support stays NA, including malicious m=0.

`build_pastel_obstruction.py` writes a separate `.base-nine` intermediate. Its
original palette, labels, nine notes, and source proofs are checked by the
unchanged reviewed base verifier. A new outer manifest authenticates the final
nine-page transformation. The future path rejects `--input-deck` artifact mode:
all notes are generated from the new snapshot. Base notes 2–6 are unchanged;
cover and final three notes are newly written. Chinese embedded notes and
Markdown must match exactly. The final PPT and actual LibreOffice PDF each need
nine pages; automatic geometry/text checks do not claim human visual acceptance.

After review, make a **new** pin with the isolated presentation interpreter:

```sh
/data/group_data/cx_group/tianshim/nb32_presentation_env/bin/python \
  scripts/agensh_network_behavior32_presentation/refresh_pastel_obstruction.py \
  --make-pin /data/group_data/cx_group/tianshim/network_behavior32_presentation_refresh_pastel_obstruction/pins/NEW.json
```

The worker accepts `--source-pin PIN --expected-source-fingerprint FP`. It uses
2 CPUs, 8 GB, no GPU, 1 hour, `preempt_cpu_qos`, and the original readiness/stop
handshake and bounded process-group cleanup. SIGUSR1 or SIGTERM preserves partial
attempts; only actual exit75 requeues its own scalar job. No final marker is
published until source, five data products, final deck, and rendered PDF validate.
New attempts never overwrite old output trees; restart reuses only authenticated
completion. Outputs and `latest.json` live under the separate group
`network_behavior32_presentation_refresh_pastel_obstruction` root. This operator
does not send, archive, or publish artifacts. Closed results need a separate
backup and visual review.

Tests (synthetic data, no inference):

```sh
/data/group_data/cx_group/tianshim/nb32_presentation_env/bin/python -m unittest discover \
  -s scripts/agensh_network_behavior32_presentation -p 'test_refresh_pastel_obstruction.py'
```
