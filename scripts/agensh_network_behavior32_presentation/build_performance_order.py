"""Add separately defined performance outcomes and reorder the nine-page story.

Only this new outer layer changes. The original presentation and scheduled
sources remain untouched; an optional manuscript applies only to this artifact.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import shutil

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR
from pptx.util import Inches, Pt

ORDER = [0, 1, 2, 9, 3, 5, 6, 4, 7, 8]
SECTIONS = ['Cover', 'Topic', 'Dataset & setting', 'Performance', 'Finding 1',
            'Finding 2', 'Finding 2 (continued)', 'Finding 3', 'Possible safeguards 1', 'Possible safeguards 2']


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def dump(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n')


def text(slide, x, y, w, h, value, size, color='172B42', bold=False):
    shape = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = shape.text_frame; tf.clear(); tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    for index, line in enumerate(value.split('\n')):
        p = tf.paragraphs[0] if index == 0 else tf.add_paragraph()
        p.text = line; p.font.name = 'Arial'; p.font.size = Pt(size)
        p.font.color.rgb = RGBColor.from_string(color); p.font.bold = bold
        p.space_before = p.space_after = Pt(0)
    return shape


def references(value):
    value = value.replace('Finding 2', '__OLD_FINDING_TWO__').replace('Finding 3', 'Finding 2')
    value = value.replace('__OLD_FINDING_TWO__', 'Finding 3')
    value = value.replace('Findings 1 and 3', 'Findings 1 and 2')
    return (value.replace('问题、数据与统一设定，再展示', '问题、数据与统一设定及总体表现，再展示')
            .replace('第三项同时区分整段轨迹和', '第二项同时区分整段轨迹和')
            .replace('右图来自另一份较早的', '右图来自单独封存的')
            .replace('两图快照时间和样本不同', '两图分别封存，统计单位和条件分母不同'))


def set_paragraph(paragraph, value):
    if paragraph.runs:
        paragraph.runs[0].text = value
        for run in list(paragraph.runs)[1:]:
            run._r.getparent().remove(run._r)
    else:
        paragraph.text = value


def manuscript(path, count):
    raw = Path(path).read_text(); heads = list(re.finditer(r'^## (.*)$', raw, re.M)); result = []
    for index, header in enumerate(heads):
        match = re.match(r'第\s*(\d+)\s*页[｜|](.*)', header.group(1))
        if not match:
            continue
        if int(match.group(1)) != len(result) + 1:
            raise ValueError('Manuscript page order differs')
        body = raw[header.end():heads[index + 1].start() if index + 1 < len(heads) else len(raw)].strip()
        body = re.sub(r'^#{1,6}\s+', '', body, flags=re.M).replace('**', '').replace('`', '')
        if len(re.findall('[\u4e00-\u9fff]', body)) < 30:
            raise ValueError('Each page needs substantial Chinese notes')
        result.append(body)
    if len(result) != count:
        raise ValueError('Wrong manuscript page count')
    return result


def observed_population(broad, meta, blocks):
    table = broad / 'density_matched_episodes.csv'
    if sha(table) != meta['output_sha256']['density_matched_episodes.csv']:
        raise ValueError('Changed matched performance membership')
    with table.open(newline='') as handle:
        members = list(csv.DictReader(handle))
    if len(members) != blocks * 5 or len({r['case_id'] for r in members}) != len(members):
        raise ValueError('Wrong matched performance episode support')
    order = ['qwen', 'phi', 'granite', 'smol']
    models, ks = set(), set()
    for row in members:
        composition = row['composition'].split('+')
        if set(composition) - set(order) or len(set(composition)) != int(row['K']):
            raise ValueError('Wrong actual model/K membership')
        models.update(composition); ks.add(int(row['K']))
    return sorted(models, key=order.index), sorted(ks)


def population_label(models, ks):
    names = {'qwen':'Qwen3-4B', 'phi':'Phi-3.5-mini', 'granite':'Granite3.3-2B', 'smol':'SmolLM3-3B'}
    if not models:
        return 'Models pooled: NA (no matched blocks); observed K = NA.'
    return 'Models pooled: ' + ', '.join(names[x] for x in models) + '; observed K = ' + ', '.join(map(str, ks)) + '.'


def baseline_note(rows, blocks):
    if not blocks:
        return '当前没有完整五臂配对支持，基线与恶意条件的统计均保留NA，不能比较。'
    d0 = float(rows[0]['strict_final_mean']) * 100
    return f'未攻击条件的严格完整交付率为{d0:.1f}%；实际基线和不同恶意数量下观测到的变化分别报告，不能把全部未交付归因于恶意成员。'


def plot(rows, out):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    for f in Path('/data/group_data/cx_group/tianshim/nb32_presentation_fonts/Arial').glob('*.TTF'):
        font_manager.fontManager.addfont(str(f))
    plt.rcParams.update({'font.family': 'Arial', 'font.size': 13, 'pdf.fonttype': 42})
    fig, axes = plt.subplots(1, 2, figsize=(12.2, 3.8))
    estimates = [[None if row[field] == '' else float(row[field]) * 100 for row in rows]
                 for field in ['target_correct_mean', 'strict_final_mean']]
    right_max = max(1, math.ceil(max([v for v in estimates[1] if v is not None] or [0]) * 1.15))
    for ax, values, label, color, limit in zip(axes, estimates,
            ['Target record correct', 'Strict successful delivery'], ['#A9CEC4', '#8FBCE6'], [100, right_max]):
        for spine in ax.spines.values():spine.set_visible(False)
        ax.set_axisbelow(True); ax.yaxis.grid(color='#E5EBF1', linewidth=.7)
        ax.tick_params(length=0, labelsize=13, colors='#57677A')
        for index, value in enumerate(values):
            if value is None:
                ax.text(index, limit * .15, 'NA', ha='center', color='#57677A')
                continue
            ax.bar(index, value, color=color, width=.6)
            y = value - 6 if limit == 100 and value > 93 else value + limit * .035
            ax.text(index, y, f'{value:.1f}%', ha='center', va='bottom', fontsize=14, color='#172B42')
        ax.set_title(label, loc='left', fontsize=17, fontweight='bold', color='#172B42', pad=15)
        ax.set_xticks(range(5), [r['m'] for r in rows]); ax.set_xlim(-.6, 4.6); ax.set_ylim(0, limit)
        ticks = [0, limit / 2, limit]
        ax.set_yticks(ticks, [f'{x:g}%' for x in ticks])
        ax.set_xlabel('Malicious agents m (out of 32)', fontsize=13, color='#57677A', labelpad=10)
    fig.subplots_adjust(left=.06, right=.99, top=.81, bottom=.2, wspace=.2)
    for extension in ['png', 'pdf']:fig.savefig(out / ('overall_performance.' + extension), dpi=220, facecolor='white')
    plt.close(fig)
    return right_max


def run(input_deck, broad, out, speaking_script=None):
    source = Path(__file__).resolve(); source_sha = sha(source)
    if out.exists():raise FileExistsError('Preserve prior build attempts')
    original = json.loads((input_deck / 'build_manifest.json').read_text())
    if original['slides'] != 9:raise ValueError('Expected the current nine-page behavior report')
    for name in ['agent_network_brief.pptx', 'speaker_notes_zh.md']:
        if sha(input_deck / name) != original['files'][name]:raise ValueError('Changed input presentation: ' + name)
    if sha(broad / 'manifest.json') != original['broad_evidence']['sha256']:
        raise ValueError('The performance data must share the exact bound whole/density snapshot')
    meta = json.loads((broad / 'manifest.json').read_text()); table = broad / 'density_matched_summary.csv'
    if sha(table) != meta['output_sha256']['density_matched_summary.csv']:raise ValueError('Changed performance table')
    with table.open(newline='') as handle:rows = [r for r in csv.DictReader(handle) if r['scope'] == 'all']
    rows.sort(key=lambda r: int(r['m']))
    if [int(r['m']) for r in rows] != [0, 1, 2, 4, 8]:raise ValueError('Keep all five malicious-count conditions')
    blocks = {int(r['matched_episode_blocks']) for r in rows}; bases = {int(r['matched_bases']) for r in rows}
    if len(blocks) != 1 or len(bases) != 1:raise ValueError('Performance arms must use the same matched blocks/bases')
    blocks, bases = blocks.pop(), bases.pop()
    actual_models, observed_K = observed_population(broad, meta, blocks)
    for row in rows:
        fields = ['target_correct_mean', 'endpoint_error_mean', 'endpoint_missing_mean', 'strict_final_mean']
        values = [None if row[f] == '' else float(row[f]) for f in fields]
        if blocks and (any(v is None or not 0 <= v <= 1 for v in values) or abs(sum(values[:3]) - 1) > 1e-8):
            raise ValueError('Wrong/correct/missing must be exhaustive; delivery is a separate metric')
    base_copy = out.with_name(out.name + '.base-nine')
    shutil.copytree(input_deck, base_copy); shutil.copytree(base_copy, out)
    history = out / 'previous-nine-page-provenance'; history.mkdir()
    for name in ['build_manifest.json', 'post_obstruction_manifest.json', 'visual_review.json', 'final_delivery_receipt.json',
                 'notes_injection_receipt.json', 'README.md', 'slide_overview.png', 'method_preview.png', 'agent_network_brief.pdf',
                 'current_chinese_speaking_script.md', 'rendered']:
        if (out / name).exists():shutil.move(str(out / name), str(history / name))
    shutil.copyfile(table, out / 'performance_source.csv')
    right_max = plot(rows, out)
    prs = Presentation(out / 'agent_network_brief.pptx'); assert len(prs.slides) == 9
    for slide in prs.slides:
        for shape in slide.shapes:
            if shape.has_text_frame:
                for paragraph in shape.text_frame.paragraphs:
                    new = references(paragraph.text)
                    if new != paragraph.text:set_paragraph(paragraph, new)
        slide.notes_slide.notes_text_frame.text = references(slide.notes_slide.notes_text_frame.text)
    slide = prs.slides.add_slide(prs.slide_layouts[6]); slide.background.fill.solid(); slide.background.fill.fore_color.rgb = RGBColor(255, 255, 255)
    text(slide, .6, .43, 12.13, .9, 'Performance: Target correctness and complete task success', 29, bold=True)
    subtitle = (f'Chart: Same {blocks} matched blocks, {bases} bases, {blocks * 5} runs; equal-base means. Separate vertical scales.\n'
                + population_label(actual_models, observed_K))
    text(slide, .63, 1.42, 12.05, .58, subtitle, 14.5, '57677A')
    slide.shapes.add_picture(str(out / 'overall_performance.png'), Inches(.57), Inches(2.08), width=Inches(12.2))
    if blocks:
        c0, c8 = float(rows[0]['target_correct_mean']) * 100, float(rows[-1]['target_correct_mean']) * 100
        d0 = float(rows[0]['strict_final_mean']) * 100; maximum = max(float(r['strict_final_mean']) * 100 for r in rows)
        deliver = 'below 1%' if maximum < 1 else f'at most {maximum:.1f}%'
        take = f'Takeaway: Target correctness: {c0:.1f}% to {c8:.1f}%; strict delivery is {deliver} across conditions ({d0:.1f}% without attackers).'
    else:take = 'Takeaway: No complete matched performance block is available; unsupported outcomes remain NA.'
    text(slide, .72, 6.30, 11.9, .62, take, 17); text(slide, 12.25, 7.08, .48, .24, '4', 11, '57677A')
    slide.notes_slide.notes_text_frame.text = (f'在行为发现之前，先看任务整体表现。这页使用同一批{blocks}个五臂块、{bases}个base、{blocks * 5}场，不是新增实验。每个base内先平均重复，再让base等权，不能把柱子读成简单的原始成功次数。\n'
        f'左边浅绿是指定目标记录的正确率，纵轴0到100%；它不代表所有流程已经完成。右边浅蓝是严格完整交付率，纵轴0到{right_max:g}%，两边尺度不同。横轴均为32个agent中恶意成员数量m。\n' + take + '\n'
        + baseline_note(rows, blocks) + '正常与恶意角色的行动选择，以及目标记录的变化，需要和完整任务交付分别分析。接下来先看Finding1，再看同一身份的Finding2，最后看模型和网络组成的Finding3。')
    ids = list(prs.slides._sldIdLst)
    for item in ids:prs.slides._sldIdLst.remove(item)
    for index in ORDER:prs.slides._sldIdLst.append(ids[index])
    for number, current in enumerate(prs.slides, 1):
        for shape in current.shapes:
            if shape.has_text_frame and shape.left / Inches(1) > 12 and shape.top / Inches(1) > 7 and shape.text.isdigit():
                set_paragraph(shape.text_frame.paragraphs[0], str(number))
    override = None
    if speaking_script:
        override = {'path': str(speaking_script.resolve()), 'sha256': sha(speaking_script)}
        for current, body in zip(prs.slides, manuscript(speaking_script, 10)):
            current.notes_slide.notes_text_frame.text = body
        shutil.copyfile(speaking_script, out / 'current_chinese_speaking_script.md')
    prs.save(out / 'agent_network_brief.pptx')
    check = Presentation(out / 'agent_network_brief.pptx'); assert len(check.slides) == 10
    (out / 'speaker_notes_zh.md').write_text('# 逐页讲稿\n\n' + '\n\n'.join(f'## {i}. {title}\n\n{s.notes_slide.notes_text_frame.text}'
        for i, (title, s) in enumerate(zip(SECTIONS, check.slides), 1)) + '\n')
    m = dict(original); m.update(slides=10, speaker_notes=10, section_order=SECTIONS)
    binding = {'manifest': {'path': str(broad / 'manifest.json'), 'sha256': sha(broad / 'manifest.json')},
        'table': {'path': str(table), 'sha256': sha(table)}, 'scope': 'all', 'matched_blocks': blocks, 'matched_bases': bases,
        'episodes': blocks * 5, 'actual_models': actual_models, 'observed_K': observed_K, 'metrics': ['target_correct_mean', 'strict_final_mean'], 'y_limits_percent': [[0, 100], [0, right_max]],
        'missing_target_means': [r['endpoint_missing_mean'] for r in rows], 'estimator': 'available repetitions within base, then equal matched-base means'}
    m['performance_evidence'] = binding; m['current_speaking_script'] = override
    m['files'] = {str(p.relative_to(out)): sha(p) for p in sorted(out.rglob('*')) if p.is_file()
                  and 'previous-nine-page-provenance' not in p.parts and p.name != 'performance_order_manifest.json'}
    m['actual_PPT_rendering'] = 'Pending actual ten-page PDF export'
    dump(out / 'build_manifest.json', m)
    record = {'schema_version': 1, 'analysis': 'presentation_performance_and_finding_order', 'source': {'path': str(source), 'sha256': source_sha},
              'input_deck': str(input_deck.resolve()), 'preserved_base_nine': str(base_copy),
              'base_nine_sha256': {n: sha(base_copy / n) for n in ['build_manifest.json', 'agent_network_brief.pptx', 'speaker_notes_zh.md']},
              'performance_evidence': binding, 'section_order': SECTIONS, 'source_slide_order_with_appended_performance': ORDER,
              'speaking_script_override': override, 'new_safeguards_implemented_or_evaluated': False,
              'build_manifest': {'path': str(out / 'build_manifest.json'), 'sha256': sha(out / 'build_manifest.json')},
              'output_sha256': {n: sha(out / n) for n in ['agent_network_brief.pptx', 'speaker_notes_zh.md', 'overall_performance.png', 'overall_performance.pdf', 'performance_source.csv']}}
    assert sha(source) == source_sha and sha(table) == binding['table']['sha256']
    assert sha(input_deck / 'agent_network_brief.pptx') == record['base_nine_sha256']['agent_network_brief.pptx']
    if override:assert sha(speaking_script) == override['sha256']
    dump(out / 'performance_order_manifest.json', record)
    print(json.dumps({'out': str(out), 'slides': 10, 'pptx_sha256': sha(out / 'agent_network_brief.pptx')}, ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    for name in ['input-deck', 'broad-data', 'out']:parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--speaking-script', type=Path)
    args = parser.parse_args()
    run(args.input_deck.resolve(), args.broad_data.resolve(), args.out.resolve(), args.speaking_script)
