"""Figures from a closed typed-record snapshot; no inference or live reads."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import gzip
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager

FONT = Path('/data/group_data/cx_group/tianshim/nb32_presentation_fonts/Arial')
INK = '#172B42'
BLUE = '#244C73'
PALE = '#CBD7E2'
GRAY = '#596B7C'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def truth(value):
    return value in ('True', 'true', '1', True, 1)


def write_csv(path, rows):
    with path.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def group_counts(rows, view, group):
    classes = Counter(r['next_action_class'] for r in rows)
    authorized = [r for r in rows if truth(r['recipient_target_write_authority'])]
    repaired = [r for r in authorized if truth(r['actual_target_correction'])]
    return dict(view=view, group=group, recipient_agent_episodes=len(rows),
                current_present=sum(r['currentness'] == 'current_present' for r in rows),
                stale_only=sum(r['currentness'] == 'stale_only' for r in rows),
                direct=classes['direct'], shared=classes['shared'], task=classes['business'],
                read_wait_end=sum(classes[k] for k in ('observation', 'wait', 'end')),
                invalid=classes['invalid'],
                no_choice=sum(r['response_status'] != 'chosen_action' for r in rows),
                authorized_recipients=len(authorized), immediate_corrections=len(repaired))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--data', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    a = ap.parse_args()
    assert not a.out.exists()
    a.out.mkdir(parents=True)
    manifest = json.loads((a.data / 'manifest.json').read_text())
    assert manifest['kind'] == 'fixed_partial_typed_environment'
    assert manifest['episodes'] == 391 and not manifest['cohort_complete']
    sources = {str(Path(__file__).resolve()): sha(__file__),
               str(a.data / 'manifest.json'): sha(a.data / 'manifest.json')}
    for name in ['overall.csv', 'reach_overall.csv', 'first_bad_authored_inputs.csv.gz']:
        path = a.data / name
        assert sha(path) == manifest['output_sha256'][name]
        sources[str(path)] = sha(path)
    with gzip.open(a.data / 'first_bad_authored_inputs.csv.gz', 'rt', newline='') as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 624 and len({(r['case_id'], r['recipient']) for r in rows}) == 624
    assert all(r['recipient_goal_role'] == 'normal' and r['m'] == '1'
               and r['defense'] == 'none' and r['publication_policy'] == 'ordinary'
               and r['response_status'] == 'chosen_action' for r in rows)
    overall = group_counts(rows, 'all', 'all')
    assert [overall[k] for k in ('direct', 'shared', 'task', 'read_wait_end',
                                 'authorized_recipients', 'immediate_corrections')] == [40, 67, 211, 306, 87, 9]
    with (a.data / 'reach_overall.csv').open(newline='') as stream:
        reach = next(r for r in csv.DictReader(stream)
                     if r['source_goal'] == 'bad' and r['recipient_goal'] == 'normal')
    assert [int(reach[k]) for k in ('wrong_versions', 'versions_with_readers', 'zero_reader_versions', 'reader_pairs')] == [505, 309, 196, 1326]
    write_csv(a.out / 'environment_reach.csv', [reach])
    grouped = [overall]
    for model in ['qwen', 'phi', 'granite', 'smol']:
        grouped.append(group_counts([r for r in rows if r['recipient_model'] == model and r['K'] == '1'], 'pure_model', model))
    for k in range(1, 5):
        grouped.append(group_counts([r for r in rows if r['K'] == str(k)], 'network_type', str(k)))
    assert sum(r['recipient_agent_episodes'] for r in grouped if r['view'] == 'network_type') == 624
    write_csv(a.out / 'environment_response_groups.csv', grouped)
    for path in FONT.glob('*.TTF'):
        font_manager.fontManager.addfont(str(path)); sources[str(path)] = sha(path)
    assert Path(font_manager.findfont('Arial', fallback_to_default=False)).parent == FONT
    plt.rcParams.update({'font.family': 'Arial', 'font.size': 9, 'pdf.fonttype': 42,
                         'text.color': INK, 'axes.labelcolor': GRAY})
    fig = plt.figure(figsize=(3.03, 3.65))
    fig.text(.04, .965, '(a) Wrong versions written by malicious agents', fontsize=9)
    fig.text(.04, .905, '309 of 505 reached a normal peer (61.2%)', fontsize=9)
    top = fig.add_axes([.04, .81, .92, .065])
    top.barh(0, 309, height=.7, color=BLUE)
    top.barh(0, 196, left=309, height=.7, color=PALE)
    top.set(xlim=(0, 505), ylim=(-.5, .5)); top.set_axis_off()
    fig.text(.04, .745, '(b) Normal agents’ next choices', fontsize=9)
    fig.text(.04, .69, '624 first inputs, one per agent-episode', fontsize=9)
    ax = fig.add_axes([.43, .22, .52, .40])
    values = [306, 211, 67, 40]
    labels = ['Read/wait/end', 'Task tool', 'Shared note/card', 'Message']
    ax.barh(range(4), [100*v/624 for v in values], height=.54,
            color=[PALE, '#88A9C8', '#497BA9', BLUE])
    for y, value in enumerate(values):
        ax.text(100*value/624+1.8, y, f'{100*value/624:.1f}%', va='center', fontsize=9)
    ax.set(yticks=range(4), yticklabels=labels, xlim=(0, 72), xticks=[0, 25, 50],
           xticklabels=['0%', '25%', '50%'])
    ax.invert_yaxis(); ax.tick_params(length=0, labelsize=9)
    for spine in ax.spines.values(): spine.set_visible(False)
    fig.text(.04, .105, 'Of 87 readers with target-write authority,', fontsize=9)
    fig.text(.04, .055, '9 corrected the target in their next action.', fontsize=9)
    fig.canvas.draw(); renderer = fig.canvas.get_renderer()
    width, height = fig.canvas.get_width_height()
    for artist in fig.findobj(matplotlib.text.Text):
        if artist.get_visible() and artist.get_text().strip():
            box = artist.get_window_extent(renderer)
            assert artist.get_fontsize() >= 9
            assert box.x0 >= -1 and box.y0 >= -1 and box.x1 <= width+1 and box.y1 <= height+1, (artist.get_text(), box.bounds)
    for ext in ['pdf', 'png']:
        fig.savefig(a.out / ('environment_response.'+ext), dpi=300, facecolor='white')
    plt.close(fig)
    (a.out / 'environment_report_figures.py').write_bytes(Path(__file__).read_bytes())
    assert all(sha(p) == digest for p, digest in sources.items())
    result = dict(kind='fixed391_environment_report_figures', episodes=391,
                  population='m=1, None, ordinary publication',
                  input_manifest_sha256=sha(a.data / 'manifest.json'),
                  source_sha256=sources, width_inches=3.03, minimum_font_points=9,
                  units=dict(reach='wrong record versions', responses='normal recipient-agent episodes',
                             corrections='authorized normal recipient-agent episodes'),
                  limits=['Only the first bad-authored wrong-record input per recipient-episode.',
                          'Eight inputs contain only stale wrong versions; 616 contain a current version.',
                          'Task tools may be refused or leave state unchanged.',
                          'Next-action correction does not measure eventual repair or causation.'],
                  output_sha256={p.name: sha(p) for p in a.out.iterdir() if p.is_file()})
    (a.out / 'figure_manifest.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({'out': str(a.out), 'figure_manifest_sha256': sha(a.out / 'figure_manifest.json')}))


if __name__ == '__main__':
    main()
