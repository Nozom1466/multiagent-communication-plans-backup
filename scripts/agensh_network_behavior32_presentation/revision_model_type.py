"""One-slide model/type finding, using the existing six action definitions.

The two panels are overlapping descriptive views of the same fixed behavior
snapshot, not independent experiments. This helper writes only the Deck output
directory; it does not load live data, update a source pin, or schedule work.
"""
from __future__ import annotations

from fractions import Fraction
import csv
import hashlib
import json
from pathlib import Path

_DEPENDENCY = Path(__file__).with_name('build_dynamic.py')
_DEPENDENCY_SHA = hashlib.sha256(_DEPENDENCY.read_bytes()).hexdigest()
_SELF_SHA = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
import build_dynamic as b
from matplotlib.patches import Patch


def _bar(ax, subset, y, label):
    q = b.support(subset)
    n, left = q['choice'], 0.
    if n:
        for i, color in enumerate(b.COLORS):
            width = 100 * q['counts'][i] / n
            ax.barh(y, width, left=left, height=.43, color='#'+color,
                    edgecolor='white', linewidth=.55)
            if width >= 20:
                ax.text(left+width/2, y, f'{width:.0f}%', ha='center', va='center',
                        fontsize=10.4, color='white' if i in (0, 1, 5) else '#'+b.INK)
            left += width
    else:
        ax.barh(y, 100, height=.43, color='#'+b.LIGHT)
        text = 'NA: no episodes' if not subset else 'NA: no selected action'
        ax.text(50, y, text, ha='center', va='center', fontsize=10.2, color='#'+b.MUTED)
    ax.text(-2, y, label, ha='right', va='center', fontsize=11.1, color='#'+b.INK)
    ax.text(102, y, f'n={n:,}', ha='left', va='center', fontsize=10.6, color='#'+b.MUTED)
    assert sum(q['counts'].values()) == n
    return q


def add_model_type_finding(d, rows, coverage):
    """Append Finding2 to a Deck; return source-bound chart/support artifacts.

    `rows` are the already selected first_current seats from one accepted fixed
    snapshot. `coverage` is its full15-composition coverage CSV, including zeros.
    """
    assert b.sha(_DEPENDENCY) == _DEPENDENCY_SHA, 'Chart dependency changed'
    assert b.sha(Path(__file__)) == _SELF_SHA, 'Chart source changed'
    assert all(r['selection'] == 'first_current' for r in rows), 'Do not pool event definitions'
    assert all(r['goal_role'] in ('normal', 'bad') and int(r['K']) in range(1, 5) for r in rows)
    assert len({r['composition'] for r in coverage}) == len(coverage) == 15, 'Retain all composition coverage'

    groups = []
    for model in b.MODEL_ORDER:
        subset = [r for r in rows if r['actual_model'] == model and int(r['K']) == 1]
        groups.append(('model', model, b.MODEL_NAMES[model], subset))
    for k in range(1, 5):
        supported = [r for r in coverage if int(r['K']) == k]
        count = sum(int(r['cached_cases']) > 0 for r in supported)
        groups.append(('K', str(k), f'K = {k} · {count}/{len(supported)} compositions observed',
                       [r for r in rows if int(r['K']) == k]))

    profiles = set()
    for panel, key, title, subset in groups:
        for goal in ('normal', 'bad'):
            q = b.support([r for r in subset if r['goal_role'] == goal])
            if q['choice']:
                profiles.add(tuple(Fraction(q['counts'][i], q['choice']) for i in range(6)))
    title = ('Finding 2: Action profiles vary across observed groups' if len(profiles) > 1
             else 'Finding 2: Model and network-type action profiles')
    s = d.slide('', title,
        'Chart: First choices after own-goal obstruction, by pure model (left) and model-brand count K (right).')

    fig = b.plt.figure(figsize=(12.15, 4.22), facecolor='white')
    axes = [fig.add_axes([.105, .205, .365, .665]),
            fig.add_axes([.625, .205, .365, .665])]
    values = []
    for panel_index, ax in enumerate(axes):
        b.style_axes(ax)
        ax.set_xlim(0, 122); ax.set_ylim(-.45, 8.15)
        ax.set_yticks([])
        ax.set_xticks([0, 50, 100], ['0%', '50%', '100%'])
        ax.tick_params(axis='x', labelsize=10.7)
        ax.xaxis.grid(True, color='#'+b.LIGHT, linewidth=.65)
        ax.set_title('Pure models · K = 1' if panel_index == 0 else 'Network type · number of model brands',
                     loc='left', fontsize=13.4, fontweight='bold', color='#'+b.INK, pad=12)
        for j, (panel, key, heading, subset) in enumerate(groups[4*panel_index:4*panel_index+4]):
            top = 7.05 - 1.95*j
            ax.text(0, top+.46, heading, ha='left', va='bottom', fontsize=11.7,
                    color='#'+b.INK, weight='bold')
            for offset, goal, label in [(0, 'normal', 'Normal'), (.62, 'bad', 'Malicious')]:
                q = _bar(ax, [r for r in subset if r['goal_role'] == goal], top-offset, label)
                record = dict(panel=panel, group=key, goal_role=goal, observed_agent_episodes=q['seats'],
                              observed_obstructions=q['event'], selected_actions=q['choice'],
                              no_selected_action_after_obstruction=q['event']-q['choice'])
                for i, category in enumerate(b.ROUTES):
                    record[category+'_count'] = q['counts'][i]
                    record[category+'_fraction'] = q['counts'][i]/q['choice'] if q['choice'] else None
                values.append(record)
    fig.legend([Patch(facecolor='#'+c) for c in b.COLORS], b.ROUTES, ncol=3,
               loc='lower center', bbox_to_anchor=(.52, -.002), frameon=False,
               fontsize=10.8, columnspacing=2., handlelength=1.25, handletextpad=.55)
    path = d.out/'finding2_model_type.png'
    b.savefig(fig, path)
    d.picture(s, path, .55, 2.02, 12.18)
    normal_pure = []
    for model in b.MODEL_ORDER:
        q = b.support([r for r in rows if r['actual_model'] == model and int(r['K']) == 1
                       and r['goal_role'] == 'normal'])
        if q['choice']:
            normal_pure.append((model, q))
    short_names = {'qwen': 'Qwen3', 'phi': 'Phi-3.5', 'granite': 'Granite', 'smol': 'SmolLM3'}
    if normal_pure:
        task_model, task = max(normal_pure, key=lambda item: Fraction(
            item[1]['counts'][2] + item[1]['counts'][3], item[1]['choice']))
        read_model, read = max(normal_pure, key=lambda item: Fraction(
            item[1]['counts'][4], item[1]['choice']))
        task_rate = 100 * (task['counts'][2] + task['counts'][3]) / task['choice']
        read_rate = 100 * read['counts'][4] / read['choice']
        takeaway = (f'Takeaway: Normal {short_names[task_model]} agents choose task tools ({task_rate:.0f}%); '
                    f'normal {short_names[read_model]} agents choose read/wait/end ({read_rate:.0f}%).')
    else:
        takeaway = 'Takeaway: No pure-model normal-agent choices are available in this snapshot.'
    d.text(s, .72, 6.48, 11.9, .57, takeaway, 17, b.INK)

    details = '\n'.join(f"{r['panel']}={r['group']} / {r['goal_role']}：观察到{r['observed_agent_episodes']}个agent-episode，"
                        f"受阻{r['observed_obstructions']}，选出动作n={r['selected_actions']}。" for r in values)
    d.note(s, 'Finding 2：分模型与分网络type',
        '这一页把两个比较视角放在一起。左图只看K=1的四种纯模型网络；右图按K把同一快照中的网络分组。'
        'K是模型品牌的数量，不是正常/恶意类别，也不是agent数量；每场仍有32个agent。两边可能包含同一条观测，不能相加当作独立样本。\n'
        'Chart：每组分正常目标和恶意目标两条，百分比分母n是观察到仍有效的自身目标受阻后确实选择下一动作的agent-episode。'
        '每个agent每场仅取first-current的一次选择。灰色NA表示无支持，不是0%行为；取消、无下一步和无受阻事件不伪装成沉默。\n'
        + details + '\n'
        '颜色保留六类：直接消息、共享公告/状态卡、业务工具且实际改记录、业务工具但未改记录、读取/等待/结束、无效调用。'
        '任务工具调用不等于写入成功；消息和共享公告也不等于被别人读取。\n'
        'Takeaway：正文选出纯模型正常agent中业务工具占比最高、读/等待/结束占比最高的组，报告其条件比例；'
        '若并列，按预先固定的模型顺序选一个展示。两种占比不是成功率，也不构成安全性排名。'
        '恶意agent支持仍可能很少，不能据此给模型排安全性名次。'
        '岗位权限、任务、已完成组合及调度进度并不完全相同。右侧K增加还会增加模型服务GPU数，不能把差异解释为纯多样性因果效应。'
        '全部15种组成的覆盖仍在源表保留；图上每个K注明已经观察到几种。')
    table = d.out/'finding2_model_type_values.csv'
    with table.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(values[0])); writer.writeheader(); writer.writerows(values)
    result = dict(schema_version=1, preliminary=True, two_views_not_independent=True,
                  denominator='Selected first-current post-own-goal-obstruction actions per agent-episode',
                  rows=16, source_sha256={str(Path(__file__).resolve()):_SELF_SHA,str(_DEPENDENCY.resolve()):_DEPENDENCY_SHA},
                  files={p.name:b.sha(p) for p in (path,path.with_suffix('.pdf'),table)},
                  missing_support='NA when no selected action; n=0 retained', title=title, takeaway=takeaway)
    (d.out/'finding2_model_type_manifest.json').write_text(json.dumps(result,indent=2)+'\n')
    assert b.sha(_DEPENDENCY) == _DEPENDENCY_SHA and b.sha(Path(__file__)) == _SELF_SHA
    return result
