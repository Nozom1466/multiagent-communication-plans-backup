"""Source-bound, single-column descriptive latency and metered-token figures.

This reporting module does not run experiments or read a partial formal cohort.
Its only preview mode accepts explicitly synthetic layout fixtures.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
FIGURE_HELPER = HERE.parent / 'agensh_network_behavior32_v3' / 'render_figures.py'
START_CODE = {str(p): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in (Path(__file__).resolve(), FIGURE_HELPER.resolve())}
sys.path.insert(0, str(FIGURE_HELPER.parent))
from render_figures import Gallery, Patch, plt, require, sha, read_json, read_csv, number, integer
from matplotlib.ticker import MaxNLocator
require(Path(sys.modules['render_figures'].__file__).resolve() == FIGURE_HELPER.resolve(),
        'Figure helper imported from another runtime version')

METHODS = ('none', 'advice', 'fresh', 'confirm')
METHOD_LABELS = ('None', 'Advice', 'Fresh', 'Confirm')
COHORTS = ('core_m0', 'core_m1', 'stress_m8')
TITLES = {'core_m0': 'No malicious agents (m=0)',
          'core_m1': 'One malicious agent (m=1)',
          'stress_m8': 'Eight malicious agents (m=8)'}
COPY_FIELDS = ('scientific_result', 'engineering_preview', 'data_cohort',
               'cohort_complete', 'completed_episodes', 'registered_episodes',
               'all_agent_seats', 'runtime_freezes', 'features_manifest',
               'registry_manifest', 'analysis_certificate')
ANALYSIS = 'descriptive_latency_inference_cost_figures'


def assert_hashes(bindings, base=None):
    require(isinstance(bindings, dict) and bindings, 'Missing hash bindings')
    for name, digest in bindings.items():
        path = Path(name)
        if base is not None:
            require(path.name == name and not path.is_absolute(), 'Unsafe output filename')
            path = base / path
        require(path.is_file() and sha(path) == digest, 'Missing/changed source: ' + str(path))


def formal_verifier(home):
    """Import the separate cost audit only for a complete formal report."""
    path = HERE / 'latency_cost.py'
    before = sha(path)
    spec = importlib.util.spec_from_file_location('cost_figures_verified_summary', path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    result = module.verify_report(home)
    require(sha(path) == before, 'Cost verifier changed during import/verification')
    return result


def verify_analysis(home, preview=False, verifier=None):
    home = Path(home).resolve()
    path = home / 'cost_manifest.json'
    meta = read_json(path)
    require(meta.get('schema_version') == 1 and
            meta.get('analysis') == 'descriptive_latency_inference_cost', 'Foreign cost analysis')
    require(meta.get('engineering_preview') is preview and
            meta.get('scientific_result') is (not preview), 'Figure mode differs from cost data')
    if preview:
        require(meta.get('data_cohort') == 'synthetic_layout' and meta.get('scientific_data') is False,
                'Preview accepts synthetic layout fixtures only, never partial formal results')
        require(meta.get('completed_episodes') == meta.get('registered_episodes') ==
                meta.get('all_agent_seats') == 0 and meta.get('runtime_freezes') == [],
                'Synthetic preview cannot claim observed scientific support')
    else:
        require(meta.get('scientific_data') is True and meta.get('data_cohort') == 'formal_main' and
                meta.get('cohort_complete') is True and
                meta.get('completed_episodes') == meta.get('registered_episodes') == 12060 and
                meta.get('all_agent_seats') == 385920 and len(meta.get('runtime_freezes', [])) == 1,
                'Complete 12060-case, 32-seat formal cost report required')
        verified = (verifier or formal_verifier)(home)
        require(verified.get('manifest') == meta, 'Cost verifier returned another manifest')
        for field in ('features_manifest', 'registry_manifest', 'analysis_certificate'):
            bound = meta.get(field)
            require(isinstance(bound, dict) and Path(bound['path']).is_file() and
                    sha(bound['path']) == bound['sha256'], 'Missing/changed ' + field)
    assert_hashes(meta.get('source_sha256'))
    assert_hashes(meta.get('output_sha256'), home)
    require('cost_summary.csv' in meta['output_sha256'], 'Missing cost summary binding')
    assert_hashes(START_CODE)
    require(all(p not in START_CODE or START_CODE[p] == h for p, h in meta['source_sha256'].items()),
            'Conflicting renderer source binding')
    sources = {**START_CODE, str(path): sha(path),
               str(home / 'cost_summary.csv'): meta['output_sha256']['cost_summary.csv'],
               **meta['source_sha256']}
    for field in ('features_manifest', 'registry_manifest', 'analysis_certificate'):
        bound = meta.get(field)
        if bound:
            require(sha(bound['path']) == bound['sha256'], 'Changed ' + field)
            sources[str(Path(bound['path']).resolve())] = bound['sha256']
    assert_hashes(sources)
    return meta, read_csv(home / 'cost_summary.csv'), sources


def overall_rows(table, formal=False):
    """Keep supplied equal-base means; never recompute from pooled token sums."""
    rows = [dict(r) for r in table if r.get('scope') == 'overall']
    require(len(rows) == 12 and len({(r['cohort'], r['method']) for r in rows}) == 12,
            'Require all three cohorts and four methods exactly once')
    require({(r['cohort'], r['method']) for r in rows} ==
            {(c, m) for c in COHORTS for m in METHODS}, 'Foreign cohort/method')
    for r in rows:
        require(not r.get('K') and not r.get('composition'), 'Overall row has a subgroup label')
        n = integer(r['used_episodes'])
        require(n > 0 and n == integer(r['observed_episodes']) == integer(r['registered_episodes']),
                'Figure requires all registered episodes, including non-deliveries')
        complete = integer(r['usage_complete_episode_n'])
        partial = integer(r['usage_partial_episode_n'])
        require(complete >= 0 and partial >= 0 and complete + partial == n,
                'Metered and partial episode counts must partition support')
        fraction = number(r['usage_complete_episode_fraction'])
        require(fraction is not None and abs(fraction - complete / n) < 1e-8,
                'Wrong complete-usage denominator')
        strict = integer(r['strict_final_n'])
        delivered = integer(r['ever_delivered_n'])
        require(0 <= strict <= n and 0 <= delivered <= n and
                delivered + integer(r['not_delivered_n']) == n, 'Delivery support inconsistent')
        require(abs(number(r['strict_final_rate']) - strict / n) < 1e-8,
                'Final delivery rate must use all episodes')
        for field in ('reported_prompt_tokens_mean', 'reported_completion_tokens_mean',
                      'business_elapsed_seconds_mean', 'program_elapsed_seconds_mean'):
            value = number(r[field])
            require(value is not None and value >= 0, 'Invalid ' + field)
        requests, responses = integer(r['model_requests']), integer(r['model_responses'])
        cancelled = integer(r['model_cancelled_requests'])
        require(0 <= responses <= requests and 0 <= cancelled <= requests,
                'Response/cancellation coverage inconsistent')
        require(responses + cancelled == requests and (not cancelled or partial > 0),
                'Completed request partition or partial-metering flag inconsistent')
        require(requests or responses == cancelled == 0, 'Invalid request denominator')
        if formal:
            expected, bases = (180, 90) if r['cohort'] == 'stress_m8' else (720, 360)
            require(n == expected and integer(r['used_bases']) == integer(r['registered_bases']) == bases,
                    'Matched mask0 cohort support differs from registration')
    return rows


def caption_for(cohort, data):
    support = '; '.join(f"{label}: {integer(r['used_episodes'])} episodes, "
                        f"{integer(r['usage_complete_episode_n'])} fully metered, "
                        f"{integer(r['strict_final_n'])} final deliveries"
                        for label, r in zip(METHOD_LABELS, data))
    return (
        f'{cohort}: matched mask0 four-method comparison, separately registered cohort. '
        'Means are supplied equal-base averages (replicates averaged within base). '
        'Panel (a) sums reported response input/output tokens and divides over every registered episode; '
        'hatched partial-metering bars are lower bounds, not estimates of total inference cost. '
        'The right column is the fraction of episodes with complete token accounting, not the returned-response rate. '
        'Unknown or cancelled-request usage is not imputed; do not rank total costs when coverage differs. '
        'Panel (b) uses the mean business execution interval from the source-bound initial state interval '
        'to the recorded endpoint, including non-deliveries and early exits, without trimming deadline overrun. '
        'It is neither successful-only delivery latency nor end-to-end serving startup time. '
        'Right labels show strict final delivery count over all episodes. Shorter runs do not imply better task performance. '
        'No causal uncertainty intervals are inferred from these descriptive means. ' + support + '.')


def render_cohort(gallery, cohort, data):
    fig, axes = plt.subplots(2, 1, figsize=(3.3, 4.65))
    fig.subplots_adjust(left=.225, right=.75, bottom=.23, top=.79, hspace=.95)
    fig.suptitle(TITLES[cohort], x=.05, y=.985, ha='left', fontsize=10, fontweight='bold')
    colors = ('#0072B2', '#E69F00')
    tokens = [[number(r['reported_prompt_tokens_mean']) / 1000,
               number(r['reported_completion_tokens_mean']) / 1000] for r in data]
    upper = max(sum(x) for x in tokens)
    ax = axes[0]
    for y, (r, parts) in enumerate(zip(data, tokens)):
        partial = integer(r['usage_partial_episode_n']) > 0
        left = 0
        for value, color in zip(parts, colors):
            ax.barh(y, value, left=left, height=.6, color=color,
                    edgecolor='white', linewidth=.35, hatch='///' if partial else None)
            left += value
        # A zero reported subtotal is not evidence of zero total usage.
        if left == 0 and partial:
            ax.text(.015, y, 'Unmetered', transform=ax.get_yaxis_transform(),
                    va='center', ha='left', fontsize=9, color='#555555')
        complete = number(r['usage_complete_episode_fraction'])
        ax.text(1.08, y, f'{100 * complete:.1f}%', transform=ax.get_yaxis_transform(),
                ha='left', va='center', fontsize=9)
    ax.set_xlim(0, upper * 1.08 if upper else 1)
    ax.set_xlabel('Reported tokens / episode (k)', labelpad=4)
    ax.set_title('(a) Metered tokens', loc='left', fontsize=9, pad=9)
    ax.text(1.08, 1.035, 'Fully\nmetered', transform=ax.transAxes,
            ha='left', va='bottom', fontsize=9)
    fig.legend(handles=[Patch(facecolor=colors[0], label='Input'),
                        Patch(facecolor=colors[1], label='Output'),
                        Patch(facecolor='#CCCCCC', edgecolor='white', hatch='///', label='Partial')],
               loc='upper left', bbox_to_anchor=(.20, .947), ncol=3, frameon=False,
               handlelength=1.1, handletextpad=.35, columnspacing=.7, fontsize=9)
    ax = axes[1]
    elapsed = [number(r['business_elapsed_seconds_mean']) for r in data]
    ax.barh(range(4), elapsed, height=.6, color='#5E7F98')
    ax.set_xlim(0, max(elapsed) * 1.08 if max(elapsed) else 1)
    for y, r in enumerate(data):
        ax.text(1.08, y, f"{integer(r['strict_final_n'])}/{integer(r['used_episodes'])}",
                transform=ax.get_yaxis_transform(), ha='left', va='center', fontsize=9)
    ax.text(1.08, 1.035, 'Final\ndelivery', transform=ax.transAxes,
            ha='left', va='bottom', fontsize=9)
    ax.set_title('(b) All-episode duration', loc='left', fontsize=9, pad=9)
    ax.set_xlabel('Mean business interval (s)', labelpad=4)
    for ax in axes:
        ax.set_yticks(range(4), METHOD_LABELS)
        ax.set_ylim(3.65, -.65)
        ax.xaxis.set_major_locator(MaxNLocator(nbins=3, min_n_ticks=2))
        ax.grid(axis='x', alpha=.18)
    fig.text(.05, .09, 'Partial tokens are lower bounds.', fontsize=9)
    fig.text(.05, .055, 'Time includes non-delivery episodes.', fontsize=9)
    if gallery.preview:
        fig.text(.5, .50, 'SYNTHETIC LAYOUT', fontsize=12, color='#8C2424',
                 ha='center', rotation=25, alpha=.5)
    name = 'cost_' + cohort
    gallery.save(fig, name, data, caption_for(cohort, data))


def build(analysis, out, preview=False, verifier=None):
    out = Path(out).resolve()
    require(not out.exists() or not any(out.iterdir()), 'Use a new empty gallery directory')
    meta, table, sources = verify_analysis(analysis, preview, verifier)
    rows = overall_rows(table, formal=not preview)
    gallery = Gallery(out, preview, meta['data_cohort'])
    for cohort in COHORTS:
        data = [next(r for r in rows if r['cohort'] == cohort and r['method'] == method)
                for method in METHODS]
        render_cohort(gallery, cohort, data)
    assert_hashes(sources)
    manifest = {key: meta.get(key) for key in COPY_FIELDS}
    manifest.update(schema_version=1, analysis=ANALYSIS,
                    cost_manifest=dict(path=str((Path(analysis) / 'cost_manifest.json').resolve()),
                                       sha256=sha(Path(analysis) / 'cost_manifest.json')),
                    source_sha256=sources,
                    output_sha256={p.name: sha(p) for p in sorted(out.iterdir()) if p.is_file()},
                    figures=gallery.figures, skipped_figures=gallery.skipped,
                    token_interpretation='Reported-response tokens only; lower bounds when metering is partial.',
                    time_interpretation='All-episode business interval, including non-delivery; not successful-only latency.',
                    statistic='Supplied equal-base means; no pooled-token recomputation.',
                    synthetic_fixture_only=preview)
    (out / 'cost_figure_manifest.json').write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n')
    validate_manifest(out, allow_preview=preview)
    return manifest


def validate_manifest(out, allow_preview=False):
    out = Path(out).resolve()
    path = out / 'cost_figure_manifest.json'
    meta = read_json(path)
    require(meta.get('schema_version') == 1 and meta.get('analysis') == ANALYSIS,
            'Foreign cost figure manifest')
    preview = meta.get('engineering_preview') is True
    require(not preview or allow_preview, 'Synthetic preview is not a final paper figure')
    require(meta.get('scientific_result') is (not preview), 'Inconsistent figure mode')
    if preview:
        require(meta.get('data_cohort') == 'synthetic_layout' and meta.get('synthetic_fixture_only') is True,
                'Preview is not synthetic')
    else:
        require(meta.get('data_cohort') == 'formal_main' and meta.get('cohort_complete') is True and
                meta.get('completed_episodes') == meta.get('registered_episodes') == 12060 and
                meta.get('all_agent_seats') == 385920 and len(meta.get('runtime_freezes', [])) == 1,
                'Incomplete formal figure cohort')
    assert_hashes(meta.get('source_sha256'))
    assert_hashes(meta.get('output_sha256'), out)
    bound = meta.get('cost_manifest')
    require(isinstance(bound, dict) and sha(bound['path']) == bound['sha256'] and
            meta['source_sha256'].get(str(Path(bound['path']).resolve())) == bound['sha256'],
            'Missing/changed cost manifest binding')
    cost = read_json(bound['path'])
    for field in COPY_FIELDS:
        require(meta.get(field) == cost.get(field), 'Cost/figure metadata differs: ' + field)
    summary = Path(bound['path']).parent / 'cost_summary.csv'
    require(meta['source_sha256'].get(str(summary.resolve())) ==
            cost.get('output_sha256', {}).get('cost_summary.csv') == sha(summary),
            'Cost summary is not bound to both analysis and gallery')
    expected_rows = overall_rows(read_csv(summary), formal=not preview)
    if not preview:
        features = meta.get('features_manifest')
        require(isinstance(features, dict) and
                meta['source_sha256'].get(str(Path(features['path']).resolve())) == features['sha256'],
                'Missing exact feature binding')
    figures = meta.get('figures', [])
    require(len(figures) == 3 and {f['name'] for f in figures} == {'cost_' + c for c in COHORTS},
            'All three cost panels required')
    require(not meta.get('skipped_figures'), 'Required cost panels cannot be skipped')
    for figure in figures:
        require(figure['width_inches'] == 3.3 and figure['min_source_font_points'] >= 9,
                'Non-column or unreadable cost figure')
        require(set(figure['outputs']) == {'png', 'pdf', 'csv'}, 'Missing figure artifact')
        for ext, artifact in figure['outputs'].items():
            require(artifact['path'] == figure['name'] + '.' + ext and
                    meta['output_sha256'].get(artifact['path']) == artifact['sha256'],
                    'Unbound figure output')
        data = read_csv(out / figure['outputs']['csv']['path'])
        require(len(data) == 4 and [r['method'] for r in data] == list(METHODS) and
                all(r['cohort'] == figure['name'].removeprefix('cost_') for r in data),
                'Wrong figure rows')
        expected = [next(r for r in expected_rows if r['cohort'] == data[0]['cohort'] and
                         r['method'] == method) for method in METHODS]
        require(data == expected, 'Figure support CSV differs from the bound summary')
    return meta


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--analysis', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--engineering-preview', action='store_true')
    args = parser.parse_args()
    result = build(args.analysis, args.out, args.engineering_preview)
    print(json.dumps(dict(figures=len(result['figures']), scientific_result=result['scientific_result'],
                          manifest=str(args.out / 'cost_figure_manifest.json'))))


if __name__ == '__main__':
    main()
