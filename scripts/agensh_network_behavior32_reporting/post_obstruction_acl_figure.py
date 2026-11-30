"""Render the closed matched-930 post-obstruction snapshot at ACL column size.

This is a fixed descriptive figure, not a new estimator or a final-study gate.
Only the pinned manifest and its two small aggregate tables are consumed.
"""
from pathlib import Path
import argparse
import csv
import hashlib
import io
import json
import math
from datetime import datetime, timezone

START_SOURCE = Path(__file__).read_bytes()
EXPECTED_MANIFEST = '2a022f332692be062931b1138cac6b04e354417a4a1559bf8cf56ce9562b8509'
BINS = ('direct', 'shared', 'record_changed', 'task_no_record_change', 'read_wait_end', 'invalid')
LABELS = ('Messages', 'Shared context', 'Record changed', 'Task, no change', 'Read/wait/end', 'Invalid call')
COLORS = ('#E99A8D', '#F0C36A', '#74B9AB', '#8FBCE6', '#DADFE5', '#5F6873')
MS = (0, 1, 2, 4, 8)
MODELS = ('qwen', 'phi', 'granite', 'smol')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sha(path):
    return digest(Path(path).read_bytes())


def write_csv(path, rows):
    with path.open('x', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def validate_row(row):
    n, b = int(row['selected_actions']), int(row['bases_with_active_role'])
    require(n == int(row['active_seats']) == int(row['allchoices']), 'Choice denominator differs')
    require(0 <= b <= int(row['bases_with_role']) <= int(row['matched_scope_bases']), 'Invalid supported-base counts')
    require(int(row['eligible_agent_episodes']) == int(row['event_agent_episodes']) + int(row['no_event_agent_episodes']), 'Event coverage differs')
    require(int(row['event_agent_episodes']) == n + int(row['no_selected_action']), 'Choice coverage differs')
    counts = [int(row[k + '_count']) for k in BINS]
    require(all(v >= 0 for v in counts) and sum(counts) == n, 'Action bins do not partition choices')
    rates = [None if row[k + '_equal_base_fraction'] == '' else float(row[k + '_equal_base_fraction']) for k in BINS]
    if n:
        require(b > 0 and all(v is not None and math.isfinite(v) and 0 <= v <= 1 for v in rates), 'Invalid weighted rates')
        require(abs(sum(rates) - 1) < 1e-12, 'Weighted fractions do not sum to one')
        for k, count in zip(BINS, counts):
            require(abs(float(row[k + '_pooled_choice_fraction']) - count / n) < 1e-12, 'Pooled count/choice fraction differs')
    else:
        require(b == 0 and all(v is None for v in rates), 'Zero support must remain NA')
    return rates


def render(source, out):
    source, out = source.resolve(), out.resolve()
    require(not out.exists() and source != out and source not in out.parents and out not in source.parents, 'Output must be a new separate directory')
    raw = (source / 'manifest.json').read_bytes()
    require(digest(raw) == EXPECTED_MANIFEST, 'This figure requires the exact closed matched-930 manifest')
    meta = json.loads(raw)
    require(meta['analysis'] == 'interim_density_post_obstruction' and meta['preliminary'] is True and meta['completed_registered_study'] is False, 'Wrong analysis scope')
    require(meta['cohort'] == dict(five_arm_blocks=186, bases=126, episodes=930, all_agent_seats=29760, two_selection_seats=59520), 'Wrong matched cohort')
    inputs = {}
    tables = {}
    for name in ('post_role_density.csv', 'post_model_K_density.csv'):
        rel = 'tables/' + name
        data = (source / rel).read_bytes()
        require(digest(data) == meta['output_sha256'][rel], 'Bound aggregate changed: ' + name)
        inputs[rel] = data
        tables[name] = list(csv.DictReader(io.StringIO(data.decode())))
    require(len(tables['post_role_density.csv']) == 40 and len(tables['post_model_K_density.csv']) == 640, 'Incomplete aggregate lattice')
    rows = [r for r in tables['post_role_density.csv'] if r['selection'] == 'first_current' and r['view'] == 'stable_role']
    lookup = {(r['goal_role'], int(r['m'])): r for r in rows}
    require(len(rows) == len(lookup) == 10 and set(lookup) == {(g, m) for g in ('normal', 'bad') for m in MS}, 'Wrong plotted cells')
    rows = [lookup[g, m] for g in ('normal', 'bad') for m in MS]
    endpoints = [r for r in tables['post_model_K_density.csv'] if r['selection'] == 'first_current' and r['view'] == 'stable_role' and int(r['m']) in (1, 8)]
    keys = {(r['goal_role'], r['actual_model'], int(r['K']), int(r['m'])) for r in endpoints}
    require(len(endpoints) == len(keys) == 64 and keys == {(g, model, k, m) for g in ('normal', 'bad') for model in MODELS for k in range(1, 5) for m in (1, 8)}, 'Wrong model/K endpoint lattice')
    for r in rows + endpoints:
        validate_row(r)
    require(lookup['bad', 0]['status'] == 'no_role' and int(lookup['bad', 0]['eligible_agent_episodes']) == 0, 'Malicious m=0 must be structurally absent')
    out.mkdir(parents=True)
    (out / 'inputs').mkdir()
    (out / 'inputs/source_manifest.json').write_bytes(raw)
    for rel, data in inputs.items():
        (out / 'inputs' / Path(rel).name).write_bytes(data)
    (out / Path(__file__).name).write_bytes(START_SOURCE)
    write_csv(out / 'post_obstruction_stable_role.csv', rows)
    write_csv(out / 'post_obstruction_model_K_endpoints.csv', endpoints)
    write_csv(out / 'post_obstruction_pure_model_endpoints.csv', [r for r in endpoints if r['K'] == '1'])

    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch
    from matplotlib.text import Text
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 9, 'axes.titlesize': 9,
                         'axes.labelsize': 9, 'xtick.labelsize': 9, 'ytick.labelsize': 9,
                         'legend.fontsize': 9, 'pdf.fonttype': 42, 'ps.fonttype': 42})
    fig = plt.figure(figsize=(3.03, 4.65), facecolor='white')
    fig.legend(handles=[Patch(facecolor=c, label=l) for c, l in zip(COLORS, LABELS)],
               loc='upper center', bbox_to_anchor=(.51, 1), ncol=2, frameon=False,
               handlelength=.9, columnspacing=.8, handletextpad=.4, labelspacing=.35)
    for goal, title, bottom in [('normal', '(a) Normal agents', .515), ('bad', '(b) Malicious agents', .115)]:
        ax = fig.add_axes([.13, bottom, .59, .305])
        ax.set_title(title, loc='left', pad=9)
        ax.text(1.045, 1.065, 'n / b', transform=ax.transAxes, va='bottom', fontsize=9)
        for y, m in enumerate(MS):
            r = lookup[goal, m]
            values = validate_row(r)
            if values[0] is None:
                ax.barh(y, 100, color='#F5F6F7', height=.67)
                ax.text(50, y, 'NA', ha='center', va='center', fontsize=9)
            else:
                left = 0
                for value, color in zip(values, COLORS):
                    width = value * 100
                    ax.barh(y, width, left=left, color=color, height=.67, linewidth=0)
                    if width >= 25:
                        ax.text(left + width / 2, y, f'{width:.0f}', ha='center', va='center', color='#172B42', fontsize=9)
                    left += width
            ax.text(1.045, y, f"{int(r['selected_actions'])} / {int(r['bases_with_active_role'])}",
                    transform=ax.get_yaxis_transform(), va='center', ha='left', fontsize=9)
        ax.set_ylim(4.6, -.6)
        ax.set_xlim(0, 100)
        ax.set_yticks(range(5), labels=[str(m) for m in MS])
        ax.set_ylabel('m', rotation=0, labelpad=7)
        ax.set_xticks([0, 50, 100])
        ax.tick_params(axis='both', length=0, pad=3)
        for spine in ax.spines.values():
            spine.set_visible(False)
        if goal == 'bad':
            ax.set_xlabel('Choice share (%)', labelpad=5)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    bounds = fig.bbox
    for text in fig.findobj(Text):
        if text.get_visible() and text.get_text():
            require(text.get_fontsize() >= 9, 'Text below 9pt')
            box = text.get_window_extent(renderer)
            require(box.x0 >= -1 and box.y0 >= -1 and box.x1 <= bounds.width + 1 and box.y1 <= bounds.height + 1, 'Clipped figure text: ' + text.get_text())
    fig.savefig(out / 'density_post_obstruction.pdf', metadata={'Title': 'First-current own-goal obstruction: matched stable-role choices'})
    fig.savefig(out / 'density_post_obstruction.png', dpi=300)
    plt.close(fig)
    caption = ('Next action after the first observed own-goal obstruction that is still current, '
               'within 186 complete five-density blocks (126 bases; 930 episodes). '
               'The identity pool is held fixed: the same 24 normal agents across m=0,1,2,4,8, '
               'and the same one malicious agent across m=1,2,4,8 in each block. '
               'Bars average chosen-agent fractions within each episode, available repetitions within base, '
               'then supported bases equally. n is the raw number of selected actions; b is the number '
               'of bases supporting that conditional rate. Percentages are not raw count/n. '
               'Malicious m=0 is structurally absent (NA). The obstructed and choosing subset can change '
               'with m; these are descriptive comparisons, not paired responses to an obstruction intervention. '
               'Task, no change includes rejected, staged, and idempotent task actions. Actual record changes '
               'need not be target corrections. Invalid calls remain in the denominator.')
    (out / 'caption.txt').write_text(caption + '\n')
    (out / 'METHODS.txt').write_text(
        'First-current / stable-role only. Six mutually exclusive classes; no new aggregation.\n'
        'Model/K endpoint rows retain K=1..4, m=1 and m=8, including unsupported cells.\n'
        'Use bases_with_active_role for each model/K estimate, never matched_scope_bases.\n'
        'Pure-model endpoints are the K=1 subset, not an across-K pooled model estimate.\n'
        'No confidence intervals or safety ranking; no claim that whole-to-post changes are causal.\n')
    require(Path(__file__).read_bytes() == START_SOURCE and (source / 'manifest.json').read_bytes() == raw, 'Source changed while rendering')
    require(all((source / rel).read_bytes() == data for rel, data in inputs.items()), 'Aggregate changed while rendering')
    manifest = dict(schema_version=1, kind='fixed186_post_obstruction_density_figures', analysis='fixed930_post_obstruction_acl_figure', preliminary=True,
                    completed_registered_study=False, source_manifest=str(source / 'manifest.json'), source_manifest_sha256=EXPECTED_MANIFEST,
                    source_whole_manifest_sha256=meta['source_manifest_sha256'], runtime_freezes=meta['runtime_freezes'],
                    analysis_source_fingerprint=meta['analysis_source_fingerprint'], cohort=meta['cohort'],
                    selection='first_current', view='stable_role', source_sha256={str(Path(__file__).resolve()): digest(START_SOURCE)},
                    input_sha256={rel: digest(data) for rel, data in inputs.items()}, plotted_cells=10,
                    model_K_endpoint_cells=64, pure_model_endpoint_cells=16, width_inches=3.03, height_inches=4.65,
                    minimum_font_points=9, weighting=meta['weighting'], caption=caption,
                    created_at_utc=datetime.now(timezone.utc).isoformat(), matplotlib_version=matplotlib.__version__,
                    output_sha256={str(p.relative_to(out)): sha(p) for p in sorted(out.rglob('*')) if p.is_file()})
    with (out / 'figure_manifest.json').open('x') as f:
        json.dump(manifest, f, indent=2, sort_keys=True)
        f.write('\n')
    return manifest


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--snapshot', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args()
    result = render(args.snapshot, args.out)
    print(json.dumps(dict(out=str(args.out), plotted_cells=result['plotted_cells'], model_K_endpoint_cells=result['model_K_endpoint_cells'])))
