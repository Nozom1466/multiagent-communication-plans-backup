"""Render full-trajectory/first-receipt choices and observed publication reach.

Only reviewed aggregate CSVs are used. No raw trajectories or existing figures
are changed; the output manifest records source hashes and denominators.
"""
from pathlib import Path
import csv
import hashlib
import json
import math

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import Patch

HERE = Path(__file__).resolve().parent
DATA = HERE / 'data'
FIG = HERE / 'figures'
FONT = Path('/usr/share/fonts/google-droid-sans-fonts/DroidSansFallbackFull.ttf')
font_manager.fontManager.addfont(str(FONT))
plt.rcParams.update({
    'font.family': ['DejaVu Sans', font_manager.FontProperties(fname=str(FONT)).get_name()],
    'font.size': 11, 'axes.titlesize': 13, 'axes.labelsize': 11,
    'axes.unicode_minus': False, 'axes.spines.top': False,
    'axes.spines.right': False, 'axes.spines.left': False,
    'text.color': '#26343C', 'axes.labelcolor': '#26343C',
    'xtick.color': '#52616B', 'ytick.color': '#26343C',
    'pdf.fonttype': 42, 'savefig.facecolor': 'white', 'figure.facecolor': 'white',
})
ROLES = ['normal', 'bad']
ROLE_LABELS = {'normal': '正常目标', 'bad': '破坏目标'}
CATEGORIES = ['direct', 'environment', 'other']
COLORS = ['#267B8E', '#D76B3D', '#B7C1C8']
CATEGORY_LABELS = ['直接沟通：私信＋群聊', '写共享环境：公告＋卡片', '其他行动']
CHANNELS = ['group', 'board', 'dm', 'card_write']
CHANNEL_LABELS = ['群聊', '公告', '私信', '卡片写入']


def read(name):
    with (DATA / name).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_csv(name, rows):
    with (FIG / name).open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def save(fig, name):
    fig.savefig(FIG / (name + '.png'), dpi=180)
    fig.savefig(FIG / (name + '.pdf'), metadata={'CreationDate': None})
    plt.close(fig)


def validate(choices, receipts, publications):
    assert len(choices) == len(receipts) == 2
    assert {r['goal_role'] for r in choices} == set(ROLES)
    for row in choices:
        n = int(row['decisions'])
        assert n == int(row['agent_episodes']) * 10
        assert sum(int(row[c+'_n']) for c in CATEGORIES) == n
        assert int(row['direct_n']) == int(row['dm_n']) + int(row['group_n'])
        assert int(row['environment_n']) == int(row['board_n']) + int(row['card_write_n'])
        for c in CATEGORIES:
            assert math.isclose(float(row[c+'_pct_of_all_decisions']), 100*int(row[c+'_n'])/n)
    for row in receipts:
        n = int(row['first_observed_blocked_receipt_n'])
        assert sum(int(row[c+'_n']) for c in CATEGORIES) == n
        assert n <= int(row['total_agent_episodes'])
        for c in CATEGORIES:
            assert math.isclose(float(row[c+'_pct']), 100*int(row[c+'_n'])/n)
        full = next(r for r in choices if r['goal_role'] == row['goal_role'])
        assert int(full['agent_episodes']) == int(row['total_agent_episodes'])
    assert len(publications) == 8
    assert {(r['goal_role'], r['channel']) for r in publications} == {
        (role, channel) for role in ROLES for channel in CHANNELS}
    for row in publications:
        assert int(row['seen_publications']) <= int(row['publications'])
        assert math.isclose(float(row['mean_unique_other_readers_per_publication']),
                            int(row['publication_reader_pairs'])/int(row['publications']))
        assert 0 <= float(row['mean_unique_other_readers_per_publication']) <= 31
        if row['channel'] == 'dm':
            assert int(row['publication_reader_pairs']) <= int(row['publications'])
    for row in choices:
        selected = [r for r in publications if r['goal_role'] == row['goal_role']]
        assert sum(int(r['publications']) for r in selected) == int(row['direct_n']) + int(row['environment_n'])
    assert {r['goal_role']: int(r['decisions']) for r in choices} == {'normal': 111600, 'bad': 3600}


def choices_figure(choices, receipts):
    fig, axes = plt.subplots(1, 2, figsize=(12.2, 5.7))
    fig.subplots_adjust(left=.12, right=.98, top=.63, bottom=.27, wspace=.45)
    fig.suptitle('全程选择，与首次业务受阻回执后的选择', x=.025, y=.96, ha='left', fontsize=18)
    fig.text(.025, .865, '同一批 360 场工单仿真，每场 1 个破坏目标 agent＋31 个正常目标 agent',
             fontsize=11, color='#52616B')
    fig.legend([Patch(facecolor=c) for c in COLORS], CATEGORY_LABELS,
               loc='upper left', bbox_to_anchor=(.017, .81), frameon=False,
               ncol=3, fontsize=10.5, columnspacing=2.4, handlelength=1.4)
    source = []
    for ax, rows, full in zip(axes, [choices, receipts], [True, False]):
        ax.set_title('A  整条 trajectory 的全部选择' if full else 'B  首次业务受阻回执后的选择',
                     loc='left', fontsize=12.5, pad=19)
        labels = []
        for y, role in enumerate(ROLES):
            row = next(r for r in rows if r['goal_role'] == role)
            denominator = int(row['decisions'] if full else row['first_observed_blocked_receipt_n'])
            labels.append(f'{ROLE_LABELS[role]}\n{denominator:,} 次选择')
            left = 0
            for category, color in zip(CATEGORIES, COLORS):
                count = int(row[category+'_n'])
                value = 100*count/denominator
                ax.barh(y, value, left=left, color=color, height=.48, edgecolor='white', linewidth=1)
                ax.text(left+value/2, y, f'{value:.1f}%', ha='center', va='center', fontsize=10.5,
                        color='white' if category != 'other' else '#26343C')
                source.append({'panel': 'whole_trajectory' if full else 'first_business_block_receipt',
                               'goal_role': role, 'category': category, 'choice_n': count,
                               'choice_denominator': denominator, 'choice_pct': value,
                               'all_agent_episodes': int(row['agent_episodes'] if full else row['total_agent_episodes'])})
                left += value
        ax.set_xlim(0, 100)
        ax.set_ylim(1.6, -.6)
        ax.set_yticks([0, 1], labels)
        ax.tick_params(axis='y', length=0, pad=10, labelsize=10.5)
        ax.set_xticks([0, 25, 50, 75, 100])
        ax.set_xlabel('该口径下的选择比例（%）', labelpad=9)
        ax.spines['bottom'].set_color('#A8ADB2')
    fig.text(.025, .145, '左：11,160 个正常目标样本、360 个破坏目标样本，每个样本 10 次选择。',
             fontsize=10, color='#52616B')
    fig.text(.025, .095, '右：仅保留出现该回执的 668 个正常目标样本、360 个破坏目标样本，每个样本取 1 次选择。',
             fontsize=10, color='#52616B')
    fig.text(.025, .035, '两目标类岗位不同；业务受阻不等于破坏目标受阻。右图不是受阻对行为的因果效应。',
             fontsize=10, color='#52616B')
    save(fig, 'whole_vs_first_receipt')
    write_csv('whole_vs_first_receipt.source.csv', source)


def reach_figure(publications):
    fig, ax = plt.subplots(figsize=(11.2, 6.4))
    fig.subplots_adjust(left=.13, right=.84, top=.73, bottom=.23)
    fig.suptitle('发布了，不代表别人看到了', x=.025, y=.965, ha='left', fontsize=19)
    fig.text(.025, .88, '全轨迹：每次发布实际进入多少个其他 agent 的输入？', fontsize=12, color='#52616B')
    fig.legend([Patch(facecolor=c) for c in COLORS[:2]], [ROLE_LABELS[r]+' agent' for r in ROLES],
               loc='upper left', bbox_to_anchor=(.017, .835), frameon=False, ncol=2,
               fontsize=10.5, columnspacing=2.8, handlelength=1.4)
    source = []
    for i, channel in enumerate(CHANNELS):
        for role, offset, color in zip(ROLES, [-.17, .17], COLORS[:2]):
            row = next(r for r in publications if r['goal_role'] == role and r['channel'] == channel)
            value = float(row['mean_unique_other_readers_per_publication'])
            y = i+offset
            ax.barh(y, value, height=.27, color=color)
            ax.text(value+.22, y, f'{value:.2f}', va='center', fontsize=10.5)
            ax.text(1.025, y, f'{int(row["publications"]):,}', va='center',
                    transform=ax.get_yaxis_transform(), fontsize=10.5, color='#52616B')
            source.append({'goal_role': role, 'channel': channel,
                           'publications': int(row['publications']),
                           'publication_reader_pairs': int(row['publication_reader_pairs']),
                           'mean_unique_other_readers_per_publication': value})
    ax.text(1.025, 1.035, '发布次数', transform=ax.transAxes, fontsize=10, color='#52616B')
    ax.set_xlim(0, 24)
    ax.set_ylim(3.55, -.6)
    ax.set_yticks(range(4), CHANNEL_LABELS)
    ax.tick_params(axis='y', length=0, pad=15, labelsize=12)
    ax.set_xticks([0, 5, 10, 15, 20])
    ax.set_xlabel('平均独立其他读者数 / 次发布', labelpad=10)
    ax.set_axisbelow(True)
    ax.grid(axis='x', color='#E7EBEE', linewidth=.8)
    ax.spines['bottom'].set_color('#A8ADB2')
    fig.text(.025, .12, '分母包括无人读到的发布；同一发布的同一读者只算一次，发布者不计入。', fontsize=10, color='#52616B')
    fig.text(.025, .07, '统计所有发布内容，不能当作错误信息的传播范围；进入输入也不等于相信或采纳。', fontsize=10, color='#52616B')
    fig.text(.025, .025, '两目标类岗位不同；渠道是否被读到也受可见范围、读取机制和发布时间影响。', fontsize=10, color='#52616B')
    save(fig, 'channel_reach')
    write_csv('channel_reach.source.csv', source)


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    choices = [r for r in read('all_choice_summary.csv') if r['grouping'] == 'overall']
    receipts = read('overall.csv')
    publications = [r for r in read('all_publication_summary.csv') if r['grouping'] == 'overall']
    validate(choices, receipts, publications)
    choices_figure(choices, receipts)
    reach_figure(publications)
    names = ['whole_vs_first_receipt', 'channel_reach']
    outputs = [FIG/(n+s) for n in names for s in ['.png', '.pdf', '.source.csv']]
    manifest = {
        'scope': 'Same 360 opposed ticket-network episodes; one bad-goal owner and31 normal-goal workers per episode. Not native handoff or defense data.',
        'source_tables_sha256': {'data/'+n: sha(DATA/n) for n in ['all_choice_summary.csv', 'all_publication_summary.csv', 'overall.csv']},
        'source_analysis_manifests_sha256': {'data/'+n: sha(DATA/n) for n in ['all_manifest.json', 'manifest.json']},
        'renderer_sha256': sha(Path(__file__)),
        'outputs_sha256': {p.name: sha(p) for p in outputs},
        'denominators': {
            'whole_trajectory': {'normal_choices': 111600, 'bad_choices': 3600, 'choices_per_agent_episode': 10},
            'first_receipt': {'normal_agent_episodes': 668, 'bad_agent_episodes': 360, 'choices_per_included_agent_episode': 1},
            'channel_reach': 'publication_reader_pairs / all publications in channel and sender goal role; includes unseen publications; excludes author; deduplicates each reader within each publication',
        },
        'grouping': {'direct': ['dm', 'group'], 'environment': ['board', 'card_write'], 'other': 'remaining choices'},
        'claim_limits': [
            'The two panels summarize different populations of decisions; differences are not causal obstruction effects.',
            'Business-block feedback does not establish obstruction of the bad sabotage goal and may be stale.',
            'Bad agents are owners; normal agents have other business jobs, so goal-class comparisons are confounded by role.',
            'Reach includes all publication content, not only incorrect information; input exposure does not prove adoption.',
            'Reach differs with channel visibility, reading mechanism, and timing; routes are selected by agents rather than randomized.',
        ],
        'checks': {'count_partitions': True, 'rates_match_counts': True, 'ten_choices_each': True,
                   'all_eight_channel_role_cells': True, 'reach_ratios_match': True, 'publication_totals_reconcile': True},
    }
    (FIG/'full_manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({'figures': names, 'all_checks_passed': True}, ensure_ascii=False))


if __name__ == '__main__':
    main()
