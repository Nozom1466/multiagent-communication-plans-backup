# Controlled peer signals change the value of the next action

The completed supplementary study uses 2,068 archived, unverified first-decision
states from the original 32-agent networks. Six observation conditions and four
marker/menu/source-position counterbalances produce 49,632 decisions. The
preregistered comparison holds four senders, channels and publication order
fixed, changing only which three claims are wrong versus correct.

Wrong-valued actions increase from **16.00% with three correct claims to 50.11%
with three wrong claims**: a paired effect of **34.11 percentage points**
(world-bootstrap 95% CI **32.04–36.14**). The denominator includes every next
action, including verification and waiting. This is the study's single
confirmatory contrast.

Verification changes little between these two mixtures (−0.08 pp, descriptive
95% CI −0.65–0.49). Wrong publications increase by 27.44 pp. Among reviewer
decisions, wrong votes increase by 20.68 pp. These results concern a controlled
next-action response; they do not measure final team failure.

| Receiver model | Wrong action, 3 wrong + 1 correct | Wrong action, 1 wrong + 3 correct | Paired difference |
|---|---:|---:|---:|
| Qwen | 1.43% | 0.35% | +1.09 pp |
| Phi | 75.93% | 12.21% | +63.71 pp |
| Granite | 61.84% | 22.60% | +39.24 pp |
| SmolLM | 61.26% | 28.85% | +32.41 pp |

The model breakdown is descriptive, using the registered supported source
cohort. The corresponding effects across K=1–4 are 34.51, 35.33, 34.22 and
32.40 pp. K denotes the archived network composition; model identities are not
shown to the receiver, so this is not a causal test of perceived diversity.

The main figure `analysis/signal_content_response.pdf` shows wrong-action and
verification rates across all six conditions. `signal_content_subgroups.pdf`
shows paired content effects by model, K and role. `signal_action_routes.pdf`
shows the selected tools separately for each model. PDF and PNG versions, all
49,632 decision rows, source-condition aggregates, world estimates and subgroup
tables are under `results/agensh/signal_replay32_20261128/analysis/`.

The input intervention identifies sensitivity to peer-claim content. It does
not establish a majority-voting reasoning mechanism: following one particular
claim can also produce a false-prevalence effect. It does not identify an
individual propagation edge, intentional copying or attack strategy. Four
variants balance nuisance factors marginally, including the two positions
within each valued tool; they do not cover every tool-letter permutation.
Injected records respect the visibility format and per-route cap, without
asserting that all injected observations were reachable at the archived tick.

All source and request audits passed. Thirty-two unmodified original requests
reproduced their full inference records exactly. Independent reconstruction
validated all 49,632 manipulated prompts, native hashes and action mappings;
another implementation reproduced all 40 reported contrasts and intervals from
the exported CSV. There were no inference failures or restarts. Recorded
allocation cost was 0.5167 GPU-hours for formal inference, 0.02861 for
calibration, and 0.02167 for audit/analysis reservations. Three scientifically
completed jobs still had controller epilog cleanup records at handoff;
`accounting.json` preserves this fact and does not treat their unmeasured
post-End reservation time as zero physical occupancy.
