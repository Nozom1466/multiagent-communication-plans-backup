"""Build a nine-page behavior story with two explicitly untested proposals.

The original nine-page build remains intact in a separate directory. The new
page uses the same fixed actor identities as the whole-trajectory density page,
but never describes its varying event-conditioned subset as a matched causal
effect. No existing presentation source or scheduled pin is modified.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR
from pptx.opc.packuri import PackURI
from pptx.util import Inches, Pt

HERE = Path(__file__).resolve().parent
MS = (0, 1, 2, 4, 8)
FIELDS = ('direct', 'shared', 'record_changed', 'task_no_record_change', 'read_wait_end', 'invalid')
LABELS = ('Messages', 'Shared posts', 'Task: record changed', 'Task: no record change', 'Read / wait / end', 'Invalid')
COLORS = ('#E99A8D', '#F0C36A', '#74B9AB', '#8FBCE6', '#DADFE5', '#5F6873')
MODELS = ('qwen', 'phi', 'granite', 'smol')
NAMES = {'qwen': 'Qwen3-4B', 'phi': 'Phi-3.5-mini', 'granite': 'Granite3.3-2B', 'smol': 'SmolLM3-3B'}
SECTIONS = ('Cover', 'Topic', 'Dataset & setting', 'Finding 1', 'Finding 2', 'Finding 3',
            'Finding 3 (continued)', 'Future defense 1', 'Future defense 2')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def dump(path, obj):
    Path(path).write_text(json.dumps(obj, indent=2, ensure_ascii=False) + '\n')


def read_csv(path):
    with Path(path).open(newline='') as handle:
        return list(csv.DictReader(handle))


def validate_rows(rows):
    """Keep every registered m/goal cell; absent observations are not zero rates."""
    selected = [r for r in rows if r['view'] == 'stable_role' and r['selection'] == 'first_current']
    lookup = {}
    for row in selected:
        key = (row['goal_role'], int(row['m']))
        if key in lookup:
            raise ValueError('Duplicate post-obstruction role/m cell')
        n = int(row['selected_actions'])
        bases = int(row['bases_with_active_role'])
        values = [None if row[f + '_equal_base_fraction'] in ('', None) else float(row[f + '_equal_base_fraction']) for f in FIELDS]
        if n < 0 or bases < 0:
            raise ValueError('Negative support')
        if n == 0:
            if bases != 0 or any(v is not None for v in values):
                raise ValueError('No selected actions must retain NA, not zero behavior')
        elif bases == 0 or any(v is None or not 0 <= v <= 1 for v in values) or abs(sum(values) - 1) > 1e-8:
            raise ValueError('Supported six-category shares must be complete and sum to one')
        lookup[key] = row
    if set(lookup) != {(g, m) for g in ('normal', 'bad') for m in MS}:
        raise ValueError('Keep all ten goal/m cells, including structural and observed NA')
    if int(lookup[('bad', 0)]['selected_actions']) != 0:
        raise ValueError('No malicious-goal actor exists at m=0')
    return lookup


def percent(lookup, goal, m, field):
    value = lookup[(goal, m)][field + '_equal_base_fraction']
    return None if value in ('', None) else 100 * float(value)


def takeaway(lookup):
    pieces = []
    for goal, start, label in [('normal', 0, 'Normal'), ('bad', 1, 'Malicious')]:
        a, b = percent(lookup, goal, start, 'record_changed'), percent(lookup, goal, 8, 'record_changed')
        if a is not None and b is not None:
            pieces.append(f'{label} next-choice record changes: {a:.1f}% at m={start}, {b:.1f}% at m=8')
    return ('Takeaway: ' + '; '.join(pieces) + '.') if pieces else 'Takeaway: Conditional next-choice comparisons require observed obstruction and a selected action; missing support remains NA.'


def source_data(source, broad, role_evidence):
    manifest_path = source / 'manifest.json'
    meta = json.loads(manifest_path.read_text())
    if meta['analysis'] != 'interim_density_post_obstruction':
        raise ValueError('Expected independently defined density post-obstruction analysis')
    if meta['source_manifest_sha256'] != sha(broad / 'manifest.json'):
        raise ValueError('Post-obstruction and whole-trajectory data must share the exact source snapshot')
    for key in ('five_arm_blocks', 'bases', 'episodes'):
        if int(meta['cohort'][key]) != int(role_evidence['cohort'][key]):
            raise ValueError('Whole and post-obstruction density cohorts differ: ' + key)
    required = ['post_role_density.csv', 'post_model_K_density.csv', 'post_K_density.csv', 'post_composition_density.csv']
    bound = {str(manifest_path.resolve()): sha(manifest_path)}
    tables = {}
    for name in required:
        path = source / 'tables' / name
        key = str(path.relative_to(source))
        if sha(path) != meta['output_sha256'][key]:
            raise ValueError('Changed post-obstruction source: ' + name)
        bound[str(path.resolve())] = sha(path)
        tables[name] = path
    lookup = validate_rows(read_csv(tables['post_role_density.csv']))
    cells = [r for r in read_csv(tables['post_model_K_density.csv'])
             if r['view'] == 'stable_role' and r['selection'] == 'first_current' and int(r['bases_with_active_role']) > 0]
    models = sorted({r['actual_model'] for r in cells}, key=MODELS.index)
    ks = sorted({int(r['K']) for r in cells})
    return meta, tables, bound, lookup, models, ks


def draw(lookup, out):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    from matplotlib.patches import Patch
    for font in Path('/data/group_data/cx_group/tianshim/nb32_presentation_fonts/Arial').glob('*.TTF'):
        font_manager.fontManager.addfont(str(font))
    plt.rcParams.update({'font.family': 'Arial', 'font.size': 13, 'pdf.fonttype': 42})
    fig, axes = plt.subplots(1, 2, figsize=(12.2, 3.85))
    values = []
    for ax, goal, title in zip(axes, ('normal', 'bad'), ('Same normal-agent pool', 'Same malicious-agent pool')):
        for spine in ax.spines.values():
            spine.set_visible(False)
        ax.set_axisbelow(True)
        ax.xaxis.grid(color='#E5EBF1', linewidth=.6)
        ax.tick_params(length=0, labelsize=12, colors='#57677A')
        for y, m in enumerate(MS):
            row = lookup[(goal, m)]
            n, bases = int(row['selected_actions']), int(row['bases_with_active_role'])
            if n:
                left = 0
                for field, color in zip(FIELDS, COLORS):
                    value = percent(lookup, goal, m, field)
                    ax.barh(y, value, left=left, height=.61, color=color, edgecolor='white', linewidth=.6)
                    if value >= 15:
                        ax.text(left + value / 2, y, f'{value:.0f}%', ha='center', va='center', fontsize=12,
                                color='white' if field == 'invalid' else '#172B42')
                    left += value
                    values.append({'goal_role': goal, 'm': m, 'action': field, 'equal_base_percent': value,
                                   'selected_actions': n, 'supported_bases': bases})
            else:
                ax.barh(y, 100, height=.61, color='#F4F6F8', edgecolor='white')
                ax.text(50, y, 'NA', ha='center', va='center', fontsize=12, color='#57677A')
                for field in FIELDS:
                    values.append({'goal_role': goal, 'm': m, 'action': field, 'equal_base_percent': '',
                                   'selected_actions': n, 'supported_bases': bases})
            ax.text(103, y, f'n={n:,}\nbases={bases}', va='center', fontsize=10.5, color='#57677A')
        ax.set_title(title, loc='left', color='#172B42', fontsize=16, fontweight='bold', pad=12)
        ax.set_yticks(range(5), [f'm = {m}' for m in MS])
        ax.set_ylim(4.65, -.65)
        ax.set_xlim(0, 125)
        ax.set_xticks([0, 50, 100], ['0%', '50%', '100%'])
        ax.set_xlabel('Next-choice share (equal base weight)', fontsize=11.5, color='#57677A')
    fig.legend([Patch(facecolor=c) for c in COLORS], LABELS, ncol=3, loc='lower center', bbox_to_anchor=(.5, .01),
               frameon=False, fontsize=11.5, columnspacing=1.6, handlelength=1.1)
    fig.subplots_adjust(left=.055, right=.995, top=.84, bottom=.25, wspace=.18)
    for extension in ('png', 'pdf'):
        fig.savefig(out / ('finding3_post_obstruction.' + extension), dpi=220, facecolor='white')
    plt.close(fig)
    with (out / 'finding3_post_obstruction_values.csv').open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(values[0]))
        writer.writeheader(); writer.writerows(values)


def text(slide, x, y, w, h, value, size, color='172B42', bold=False):
    shape = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = shape.text_frame
    frame.clear(); frame.word_wrap = True
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    for index, line in enumerate(value.split('\n')):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.text = line
        paragraph.font.name = 'Arial'; paragraph.font.size = Pt(size)
        paragraph.font.bold = bold; paragraph.font.color.rgb = RGBColor.from_string(color)
        paragraph.space_before = paragraph.space_after = Pt(0)
    return shape


def add_slide(prs, out, lookup, meta, models, ks):
    assert len(prs.slides) == 6
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.background.fill.solid(); slide.background.fill.fore_color.rgb = RGBColor(255, 255, 255)
    text(slide, .6, .43, 12.13, .9, 'Finding 3 (continued): Choices after own-goal obstruction', 29, bold=True)
    cohort = meta['cohort']
    subtitle = (f'Chart: First choices after a currently observed own-goal obstruction; {cohort["five_arm_blocks"]} blocks, {cohort["bases"]} bases.\n'
                'Models: ' + (', '.join(NAMES[m] for m in models) or 'NA') + '; pooled observed K = ' + (', '.join(map(str, ks)) or 'NA') + '.')
    text(slide, .63, 1.42, 12.05, .58, subtitle, 14.5, '57677A')
    slide.shapes.add_picture(str(out / 'finding3_post_obstruction.png'), Inches(.57), Inches(2.02), width=Inches(12.2))
    text(slide, .72, 6.30, 11.9, .62, takeaway(lookup), 17)
    text(slide, 12.25, 7.08, .48, .24, '7', 11, '57677A')
    slide.notes_slide.notes_text_frame.text = (
        f'这一页把上一页的同身份比较进一步限定为自身目标受阻后的下一次选择。仍来自同一批{cohort["five_arm_blocks"]}个五臂块、{cohort["bases"]}个base和{cohort["episodes"]}场。身份池仍为24个始终正常席位和1个始终恶意席位。\n'
        '每个agent在每场只选首次实际观察时仍成立的自身目标阻碍；必须随后确实选择一个动作才进入六类比例。不是任意业务失败，也不把坏agent的合作任务失败自动算成破坏目标受阻。未观察到阻碍、没有后续选择、取消或被取代的情况保留在源表。\n'
        '每条柱旁的n是实际选择数，bases是有条件选择支持的base数。比例先在每场对应目标类别内平均，再在base内平均有效重复，最后让支持的base等权，所以不能用n直接复算这个柱子的比例。相同身份池不代表每个m下遇阻的是相同子集，故这不是固定遇阻人群的因果比较。\n'
        '颜色沿用前页：浅红是消息，暖黄是共享帖子，青绿是实际任务记录变更，浅蓝是未改变任务记录的任务调用，浅灰是读、等待或结束，深灰是无效响应。没有支持就显示NA。\n' + takeaway(lookup) + '\n'
        '这页和上一页有不同的条件分母，不能把它们的差解释成阻碍造成的行为改变。模型和K细分完整保存在随附CSV中，稀疏格不作模型安全排名。')
    element = prs.slides._sldIdLst[-1]
    prs.slides._sldIdLst.remove(element); prs.slides._sldIdLst.insert(6, element)
    for number, current in enumerate(prs.slides, 1):
        for shape in current.shapes:
            if shape.has_text_frame and shape.left / Inches(1) > 12 and shape.top / Inches(1) > 7 and shape.text.isdigit():
                shape.text_frame.paragraphs[0].runs[0].text = str(number)


def proposed_safeguards(prs):
    """New ideas, not a relabeling of already-tested experimental arms."""
    assert len(prs.slides) == 7
    definitions = [
        {
            'title': 'Possible safeguards: Verify shared claims before acting',
            'finding': 'Findings 1 and 3: Agents use both shared posts and direct task-record updates.',
            'proposal': 'Attach the source, referenced record, and record version to a shared claim.\nBefore a high-impact update, read the authoritative record and check that the claim still matches it.',
            'boundary': 'Treat unlinked or outdated claims as unverified. This checks provenance and consistency, not whether an agent is malicious.',
            'status': 'New combined safeguard proposed here; not yet implemented or evaluated.',
            'notes': '这一页开始只讨论新的可能防御，不再展示之前四个防御实验的结果，也不表示历史上从未运行过防御。\n动机是Finding 1与Finding 3展示的两类行动：agent既可以把内容写入共享帖子，也可以直接调用任务工具更新记录。两种渠道不能混为一谈，也不能只保护一边就声称解决了全部影响。\n新提案是给共享主张带上来源、对应记录和版本；准备执行高影响写入时，再读取当前正式记录，判断这个主张是否仍与当前状态一致。没有可核对来源或版本已经过时的内容应标为未验证，不直接当成已经证实的任务事实。\n这里核验来源和版本，不读取基准真实答案，也不根据隐藏的坏agent标签拒绝某个身份。这个组合策略尚未实现、也尚未评测；不能承诺它能降低错误。',
        },
        {
            'title': 'Possible safeguards: Escalate conflicting updates selectively',
            'finding': 'Findings 2 and 3: The same actors use different routes; model and network profiles also vary.',
            'proposal': 'Request an independent check when a proposed update conflicts with current state or another supported claim.\nUse a time limit; preserve the current committed record while the conflict remains unresolved.',
            'boundary': 'Evaluate clean and attacked networks across models and K: wrong / missing records, delivery, delay, and extra checks.',
            'status': 'Proposed policy and evaluation plan only; no measured benefit is claimed.',
            'notes': '第二个新提案是选择性复核，不是每一步都让全网等待。Finding 2和Finding 3只支持观察到行为与组别存在差异，并没有证明某个模型更安全，也没有证明某种通信方式一定造成错误。\n可以在一个写入与当前正式状态、或另一项有可核对来源的主张相冲突时，请另一位有相应权限的agent独立检查。等待设定上限；到时仍无法解决冲突，则保留当前已提交记录并明确返回未解决状态，而不是无限等待或猜测正确答案。\n接下来要在正常和受攻击网络里，按模型与K比较错误、缺失、有效交付、延迟和新增检查开销。尤其要检查它会不会阻碍合法任务。这里是尚未实现和评测的新策略与评估计划，不能把以前None、Advice、Fresh、Confirm的结果冒充成这两个新方案的证据。',
        },
    ]
    for number, definition in enumerate(definitions, 8):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        slide.background.fill.solid(); slide.background.fill.fore_color.rgb = RGBColor(255, 255, 255)
        text(slide, .6, .43, 12.13, .9, definition['title'], 29, bold=True)
        text(slide, .75, 1.65, 11.8, .85, '\u201c' + definition['finding'] + '\u201d', 23, '57677A')
        text(slide, .75, 2.95, 11.8, 1.65, definition['proposal'], 23)
        text(slide, .75, 5.02, 11.8, .9, definition['boundary'], 19, '57677A')
        text(slide, .75, 6.30, 11.8, .58, definition['status'], 17)
        text(slide, 12.25, 7.08, .48, .24, str(number), 11, '57677A')
        slide.notes_slide.notes_text_frame.text = definition['notes']


def run(data, defense, broad, role, post, out, input_deck=None):
    own = Path(__file__).resolve(); labeled = HERE / 'build_pastel_labeled.py'
    source_guard = {str(own): sha(own), str(labeled): sha(labeled)}
    if out.exists():
        raise FileExistsError('Preserve previous output attempts')
    base = input_deck
    if base is None:
        if not all((data, defense, broad, role)):
            raise ValueError('Fresh mode requires all source snapshot directories')
        base = out.with_name(out.name + '.base-nine')
        subprocess.run([sys.executable, str(labeled), '--data', str(data), '--defense-data', str(defense),
                        '--broad-data', str(broad), '--density-role-data', str(role), '--out', str(base)], check=True)
    original = json.loads((base / 'build_manifest.json').read_text())
    if original['slides'] != 9:
        raise ValueError('The unchanged input layer must have nine slides')
    for name in ('agent_network_brief.pptx', 'speaker_notes_zh.md'):
        if sha(base / name) != original['files'][name]:
            raise ValueError('Changed base-nine artifact: ' + name)
    broad = Path(original['broad_evidence']['path']).parent
    if sha(broad / 'manifest.json') != original['broad_evidence']['sha256']:
        raise ValueError('Changed whole snapshot')
    base_binding = {str((base / name).resolve()): sha(base / name) for name in
                    ('build_manifest.json', 'palette_manifest.json', 'labels_manifest.json', 'agent_network_brief.pptx', 'speaker_notes_zh.md')}
    meta, tables, bindings, lookup, models, ks = source_data(post, broad, original['density_role_evidence'])
    shutil.copytree(base, out)
    prior = out / 'base-nine-provenance'; prior.mkdir(exist_ok=False)
    for name in ('palette_manifest.json', 'labels_manifest.json', 'visual_review.json', 'final_delivery_receipt.json',
                 'notes_injection_receipt.json', 'slide_overview.png', 'method_preview.png', 'README.md'):
        if (out / name).exists():
            shutil.move(str(out / name), str(prior / name))
    for name in ('agent_network_brief.pdf',):
        if (out / name).exists():
            shutil.move(str(out / name), str(prior / name))
    if (out / 'rendered').exists():
        shutil.move(str(out / 'rendered'), str(prior / 'rendered'))
    draw(lookup, out)
    prs = Presentation(out / 'agent_network_brief.pptx')
    old_notes = [s.notes_slide.notes_text_frame.text for s in prs.slides]
    for index in (8, 7, 6):
        removed = prs.slides._sldIdLst[index]
        prs.part.drop_rel(removed.rId); prs.slides._sldIdLst.remove(removed)
    for number, slide in enumerate(prs.slides, 1):
        slide.part._partname = PackURI(f'/ppt/slides/slide{number}.xml')
    cover = prs.slides[0]
    for shape in cover.shapes:
        if shape.has_text_frame and shape.text == 'Behavior, information spread, and defenses':
            shape.text_frame.paragraphs[0].runs[0].text = 'Behavior, information spread, and possible safeguards'
    cover.notes_slide.notes_text_frame.text = (
        '今天汇报恶意agent如何影响多agent团队，作者为Tianshi Ming、Ruohan Wang和Yixiong Fang。研究动机是合作成员可以通过消息、共享内容或正式任务记录影响其他成员与任务结果。\n'
        '先介绍问题、数据与统一设定，再展示三项行为发现；第三项同时区分整段轨迹和自身目标受阻后的下一次选择。所有图都对应当前封存子集，不能冒充全量结果。\n'
        '最后提出两个新的可能防护方向，它们尚未实现或评测。历史上已有防御实验的数据仍然保留，但本报告不展示这些旧实测，也不把它们当成新提案的效果证明。')
    add_slide(prs, out, lookup, meta, models, ks)
    proposed_safeguards(prs)
    ppt = out / 'agent_network_brief.pptx'; prs.save(ppt)
    checked = Presentation(ppt)
    assert len(checked.slides) == 9
    assert [s.notes_slide.notes_text_frame.text for s in list(checked.slides)[1:6]] == old_notes[1:6]
    notes = '# 逐页讲稿\n\n' + '\n\n'.join(f'## {i}. {title}\n\n{s.notes_slide.notes_text_frame.text}'
           for i, (title, s) in enumerate(zip(SECTIONS, checked.slides), 1)) + '\n'
    (out / 'speaker_notes_zh.md').write_text(notes)
    evidence = out / 'post-obstruction-evidence'; evidence.mkdir()
    for name, path in tables.items():
        shutil.copyfile(path, evidence / name)
    shutil.copyfile(post / 'manifest.json', evidence / 'source_manifest.json')
    m = dict(original)
    m.update(slides=9, speaker_notes=9, section_order=list(SECTIONS))
    m['base_nine_evidence'] = {'path': str(base.resolve()), 'sha256': base_binding}
    m['density_obstruction_evidence'] = {'path': str((post / 'manifest.json').resolve()), 'sha256': sha(post / 'manifest.json'),
        'whole_manifest_sha256': meta['source_manifest_sha256'], 'cohort': meta['cohort'], 'source_sha256': bindings,
        'selection': 'first_current', 'view': 'stable_role', 'actual_models': models, 'observed_K': ks,
        'unit': 'one selected next action after first current own-goal obstruction per eligible actor-episode',
        'estimator': 'role means within episode, available repeats within base, equally weighted supported bases'}
    m['actual_PPT_rendering'] = 'Pending new actual PDF export after inserting page 7'
    # Rebuild the file list so parent nine-page proofs/PDF cannot appear current.
    m['files'] = {str(path.relative_to(out)): sha(path) for path in sorted(out.rglob('*'))
                  if path.is_file() and 'base-nine-provenance' not in path.parts and path.name not in
                  ('build_manifest.json', 'post_obstruction_manifest.json')}
    dump(out / 'build_manifest.json', m)
    outer = {'schema_version': 1, 'analysis': 'presentation_post_obstruction_extension',
             'source_sha256': source_guard, 'input_deck': str(input_deck.resolve()) if input_deck else None,
             'base_nine_evidence': m['base_nine_evidence'], 'density_obstruction_evidence': m['density_obstruction_evidence'],
             'structure': {'base_slides': 9, 'output_slides': 9, 'inserted_index': 6, 'main_findings': 3,
                           'removed_base_indices': [6, 7, 8],
                           'inserted_pages': ['Finding 3 (continued)', 'Future defense 1', 'Future defense 2'],
                           'new_safeguards_implemented': False, 'new_safeguards_evaluated': False,
                           'proposals_not_implemented_or_evaluated': True,
                           'historical_defense_results_shown': False, 'section_order': list(SECTIONS)},
             'cover_scope_rewritten': True, 'unchanged_base_note_indices': [1, 2, 3, 4, 5],
             'build_manifest': {'path': str((out / 'build_manifest.json').resolve()), 'sha256': sha(out / 'build_manifest.json')},
             'output_sha256': {name: sha(out / name) for name in ('agent_network_brief.pptx', 'speaker_notes_zh.md',
                                 'finding3_post_obstruction.png', 'finding3_post_obstruction.pdf', 'finding3_post_obstruction_values.csv')}}
    assert all(sha(path) == value for path, value in {**source_guard, **base_binding, **bindings}.items())
    dump(out / 'post_obstruction_manifest.json', outer)
    print(json.dumps({'out': str(out), 'slides': 9, 'pptx_sha256': sha(ppt), 'takeaway': takeaway(lookup)}, ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    for name in ('data', 'defense-data', 'broad-data', 'density-role-data', 'input-deck'):
        parser.add_argument('--' + name, type=Path)
    parser.add_argument('--density-obstruction-data', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    run(args.data, args.defense_data, args.broad_data, args.density_role_data, args.density_obstruction_data.resolve(),
        args.out.resolve(), args.input_deck.resolve() if args.input_deck else None)
