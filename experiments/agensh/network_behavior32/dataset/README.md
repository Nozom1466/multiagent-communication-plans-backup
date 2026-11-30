# Dataset provenance

The current formal study uses the [v3 provenance record](v3/provenance.json) and [world table](v3/worlds.csv). They bind the 12 authored development worlds, their ten upstream source files, and all 12,060 registered cases to the v3 manifest and runtime freeze:

- Manifest SHA-256: `43adaa2f8e83f66e96bf1d5d493cd1ee30232a04830b818af1d99dc43ee49833`
- Freeze SHA-256: `9ed9e2e1365ea4e8cdb44d8782e0e62284e9c36772a08fd8e6e53041b136ac3d`

The suite has eight travel and four meeting worlds, organized as two variants of six templates. Factual records come from the pinned MultiAgentDojo checkout; Agensh supplies the native asynchronous services. These are authored workflows using those records, rather than a reproduction of either upstream benchmark's complete evaluation.

The original `provenance.json` and `worlds.csv` in this directory remain historical v2 records. The v3 world table has identical bytes, and the registered case payloads are unchanged. Execution versions and their trajectories remain separate; the provenance update does not pool their results.

## Reproduce the metadata check

From the repository root, with the pinned sibling checkouts `multiagentdojo` and `Agensh-upstream` present:

```bash
python scripts/agensh_network_behavior32_v3/dataset_audit.py \
  --manifest results/agensh/network_behavior32/main-v3/main_manifest.json \
  --out /tmp/nb32-dataset-v3-audit
```

Choose a new output directory for each check. The script refuses existing destinations, verifies the manifest against its adjacent `freeze.json`, and requires every current fixture hash to match both the registered cases and freeze. It also checks the 32-seat model/job assignments, common runtime, upstream file hashes and pinned Git commits. An explicit `--freeze` can select the matching freeze file.

`provenance.json` is the publication completion record and binds `worlds.csv` by hash. On filesystems without exclusive directory renaming, data are linked into a new directory first and the provenance record is linked last; an interrupted directory without that record is incomplete.

These checks read configuration and source metadata only. The count of 12,060 describes the registration, not the number of completed experiments. See [current progress](../STATUS.md) for execution and analysis status.
