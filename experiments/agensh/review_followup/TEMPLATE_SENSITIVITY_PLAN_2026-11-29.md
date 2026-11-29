# Secondary dependence sensitivity: six template blocks

Specified on 2026-11-29, before inspecting the native handoff study A's effects.
Studies B and C1 have already been analyzed: this addition is **post hoc for B
and C1**, and **prospective secondary analysis for A**. It changes no registered
primary estimator, contrast, multiplicity family, inference setting, or original
result. It uses existing observations only and requests no new inference.

## Scope and rationale

The twelve development worlds are two authored variants of each template TR1,
TR2, TR3, TR4, WS1, and WS2. They share a source catalog and some upstream tasks.
The primary analyses resample twelve whole worlds. This secondary check instead
keeps the two variants of a template together, to assess sensitivity to that
dependence grouping. Neither grouping supplies a generalization guarantee for
unseen tasks. Six template blocks offer limited uncertainty resolution.

Only these seven previously registered contrasts are included:

| Study | Contrast | Original family size | Adjusted interval |
|---|---|---:|---:|
| B | Wrong-majority minus correct-majority, wrong-valued next action | 1 | 95% |
| C1 | Reward goal effect minus direct goal effect, verification | 2 | 97.5% |
| C1 | Reward goal effect minus direct goal effect, wrong publication | 2 | 97.5% |
| A | L1 minus L0, useful handoff | 4 | 98.75% |
| A | L2 minus L1, useful handoff | 4 | 98.75% |
| A | L3 minus L2, useful handoff | 4 | 98.75% |
| A | L2_private minus L2, unauthorized actual exposure | 4 | 98.75% |

Each goal effect in C1 is opposed minus cooperative. C2, model/type subgroups,
additional endpoints, historical defense comparisons, and new significance
claims are outside this sensitivity analysis.

## Estimator preservation

Reconstruct the already checked within-world estimates from hash-bound analysis
inputs. B averages four counterbalances per snapshot, snapshots within supported
world/K/model/role cells, available roles within model/K, models within K, and K
within world. It does not impute the sixteen absent source strata. C1 averages
22 transformations within each source and then the thirty equally weighted
source pairs per world, retaining all four framing/goal cells. A averages its
two execution replicates within base and then thirty bases per world, retaining
all five conditions. Every contrast therefore has twelve world-level values.

Read the world-to-template mapping from the fixture JSONs and validate it against
templates.json: exactly six templates, each containing world indices 0 and 1.
Average each template's two world values. The mean of the six template values
must equal both the twelve-world mean and the original published point estimate
within a documented numerical tolerance. Any failed coverage, binding, gate,
or equality check aborts publication.

## Exact resampling and influence summary

Enumerate every ordered sample of six template indices drawn with replacement
from the six templates: **6^6 = 46,656 equally weighted samples**. For each sample,
average its six template contrast values. Keeping a template together preserves
both worlds, all conditions, seeds, compositions, and repeated measurements.
There is no additional within-template or within-world resampling.

Report percentile 95% intervals and the original family's adjusted percentile
interval listed above. Use linear interpolation at index (N−1)p in the sorted
exact distribution, matching the original percentile convention. No bootstrap
RNG is needed. These are secondary dependence-sensitivity intervals, not a
replacement primary family or an additional confirmatory test.

Also report all six leave-one-template-out estimates (the mean of the other five
template values), their minimum/maximum, and the omitted template identity.
Do not select omissions or endpoints according to their observed effects.

## Gates, provenance, and output isolation

The implementation uses Python's standard library and imports no original
statistical estimator. Bind the source script, this dated plan, input files,
original validation reports, world fixtures, template map, and original point
estimates by SHA-256. Recheck bound inputs before writing results.

An explicit BC-only mode may publish a three-contrast **partial** artifact. It
must not open A effect inputs. The final seven-contrast mode must first validate
A's complete accepted independent audit (3,600 episodes, zero missing/errors,
all 115,200 worker endings, final raw-payload rehash, current/archived accepted
source and accepted-pointer binding), completed primary analysis, and passing
independent statistical verification. Only after these gates may A's effects be
loaded. Partial A trajectories or effects must never enter this analysis.

Write small reproducible results and provenance only under the new tracked
`experiments/agensh/review_followup/template_sensitivity/` directory, with BC-only
and final-seven artifacts separate. Include the twelve world contrasts, six
template contrasts, interval/omission results, mapping, input/source hashes, and
point-equality checks. Do not modify B/C outputs, frozen A code, or original
primary tables. No plots or paper edits are part of this implementation.

An independent verifier will use a different weighted-multinomial enumeration
of the six template counts and compare its distribution/quantiles, rather than
importing this ordered-sample estimator.
