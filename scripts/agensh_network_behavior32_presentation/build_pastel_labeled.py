"""Build the revised nine-slide story with a matched behavioral Finding 3.

Current-artifact mode preserves its already approved Chinese notes. Fresh mode
delegates to the unchanged pastel builder and retains dynamically built notes.
No source from the existing refresh pin is modified.
"""
from __future__ import annotations
import argparse
import csv
import gzip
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
ORDER = ['qwen','phi','granite','smol']
NAMES = {'qwen':'Qwen3-4B','phi':'Phi-3.5-mini','granite':'Granite3.3-2B','smol':'SmolLM3-3B'}


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def observed_support(data,broad):
    binding={}
    def checked(root,manifest,name):
        path=root/name;actual=sha(path)
        if actual!=manifest['output_sha256'][name]:raise ValueError('Changed source: '+str(path))
        binding[str(path)]=actual;return path
    post=json.loads((data/'snapshot_manifest.json').read_text());whole=json.loads((broad/'manifest.json').read_text())
    binding[str(data/'snapshot_manifest.json')]=sha(data/'snapshot_manifest.json')
    binding[str(broad/'manifest.json')]=sha(broad/'manifest.json')
    with gzip.open(checked(data,post,'selected_own_task_seats.csv.gz'),'rt',newline='') as handle:
        rows=[r for r in csv.DictReader(handle) if r['selection']=='first_current'
              and r['has_event'] in ('True','true','1') and r['response_status']=='chosen_action']
    with checked(broad,whole,'whole_behavior_m1_model_K.csv').open(newline='') as handle:
        wr=[r for r in csv.DictReader(handle) if int(r['active_agent_episodes'])>0]
    return {'post_models':sorted({r['actual_model'] for r in rows},key=ORDER.index),
            'whole_models':sorted({r['actual_model'] for r in wr},key=ORDER.index),
            'post_K':sorted({int(r['K']) for r in rows}),
            'whole_K':sorted({int(r['K']) for r in wr}),
            'input_sha256':binding}


def label_lines(support):
    left,right=support['whole_models'],support['post_models']
    if left==right:
        first='Chart: Pooled models: '+', '.join(NAMES[m] for m in left)+'.' if left else 'Chart: No observed model support in either sample.'
    else:
        union=sorted(set(left)|set(right),key=ORDER.index)
        first='Chart: Models across the two samples: '+', '.join(NAMES[m] for m in union)+'.'
    left,right=support['whole_K'],support['post_K']
    if left==right:
        ks=', '.join(map(str,left)) if left else 'NA'
        absent=' (K = 3 absent)' if 3 not in left else ''
        second=f'Pooled K = {ks}{absent}; n: left = agent-episodes, right = post-obstruction choices.'
    else:
        second='Observed K—whole: '+(','.join(map(str,left)) or 'NA')+'; post: '+(','.join(map(str,right)) or 'NA')+'; n = agent-episodes / post-obstruction choices.'
    return [first,second]


def replace_text(shape,text):
    paragraph=shape.text_frame.paragraphs[0]
    if paragraph.runs:
        paragraph.runs[0].text=text
        for run in list(paragraph.runs)[1:]:run._r.getparent().remove(run._r)
    else:paragraph.text=text
    for extra in list(shape.text_frame.paragraphs)[1:]:extra._p.getparent().remove(extra._p)


def eight_slide_story(prs):
    """Keep two behavioral findings; retain density only as a separate artifact."""
    assert len(prs.slides)==10
    for index in [6,5]:
        removed=prs.slides._sldIdLst[index]
        prs.part.drop_rel(removed.rId);prs.slides._sldIdLst.remove(removed)
    assert len(prs.slides)==8
    # python-pptx names an added slide from the remaining slide count. Compact
    # the retained parts first so old slide9 cannot collide with the new one.
    for number,current in enumerate(prs.slides,1):
        current.part._partname=PackURI(f'/ppt/slides/slide{number}.xml')
    method=prs.slides[5]
    for shape in list(method.shapes):
        if shape.has_text_frame and shape.text.startswith('Finding 3:'):
            shape._element.getparent().remove(shape._element)
        elif not shape.has_text_frame and abs(shape.top/Inches(1)-4.2)<.01:
            shape._element.getparent().remove(shape._element)
        elif shape.has_text_frame and shape.text.startswith('The safeguards target'):
            replace_text(shape,'The safeguards target task-record updates, motivated by Finding 1.')
        elif shape.has_text_frame and shape.text.startswith('Confirm adds'):
            shape.top=Inches(4.35)
    method.notes_slide.notes_text_frame.text=(
        '这一页只根据Finding 1中关于任务记录更新的行为分析说明防御动机。消息以外的任务操作也需要被检查，因此我们把额外规则放在selection提交之前。\n'
        'None没有额外防御；Advice只提醒先核验。Fresh要求提交者先读取当前selection版本，再修改该字段。Confirm在Fresh基础上要求另一位有权限的agent确认，两项检查都通过才提交。规则不读取恶意身份，也不使用基准正确答案作为oracle。\n'
        '这些是已注册的方法，不代表当前已经证明哪个最好。评估需要同时报告目标错误、目标缺失和有效交付，覆盖正常与受攻击条件。Finding 2中的模型与组成差异提示比较需要保留分组支持。当前展示的防御子集是m0与m1，不替代全量条件的最终验收。')
    last=prs.slides[7]
    model_takeaway=next(shape.text.removeprefix('Takeaway: ') for shape in prs.slides[4].shapes if shape.has_text_frame and shape.text.startswith('Takeaway:'))
    for shape in list(last.shapes):
        if shape.has_text_frame and (shape.text=='Propagation' or 'record edit reached' in shape.text or shape.text=='A task-record edit can enter several other agents’ inputs.'):
            shape._element.getparent().remove(shape._element)
        elif shape.has_text_frame and shape.text.startswith('Observed behavior, information paths,'):
            replace_text(shape,'Observed behavior, model profiles, and safeguard trade-offs.')
        elif shape.has_text_frame and abs(shape.top/Inches(1)-4.34)<.01:
            shape.top=Inches(3.55)
            replace_text(shape,'Model profiles' if shape.text=='Malicious membership' else model_takeaway)
        elif shape.has_text_frame and abs(shape.top/Inches(1)-5.46)<.01:
            shape.top=Inches(5.0)
    last.notes_slide.notes_text_frame.text=(
        '最后总结两个观察及防御实测：完整轨迹与自身目标受阻后的工具选择需要分开看；模型和网络组成的面板保留样本量与缺失。消息、共享内容与实际任务记录变更是不同动作类别。\n'
        '防御必须同时看错误、缺失和合法任务交付。具体方向和数字以本页及Results的新快照为准，不预设某方法一定更优。几组图使用不同固定样本与统计单位，不合并成同一总体，也不做模型安全排名或纯多样性因果结论。完整注册分析仍然是单独的最终验收要求。')
    for number,slide in enumerate(prs.slides,1):
        note=slide.notes_slide.notes_text_frame
        note.text=note.text.replace('四项观察','两项观察').replace('四个观察','两个观察')
        for shape in slide.shapes:
            if shape.has_text_frame and shape.left/Inches(1)>12 and shape.top/Inches(1)>7 and shape.text.isdigit():
                replace_text(shape,str(number))


def add_role_finding(prs, source, broad, out):
    """Insert source-bound whole-trajectory same-seat behavior, not error density."""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    tables=source/'tables' if (source/'tables').is_dir() else source
    manifest_path=source/'manifest.json' if (source/'manifest.json').exists() else tables/'manifest.json'
    meta=json.loads(manifest_path.read_text())
    assert meta['analysis']=='interim_density_role_behavior'
    assert meta['source_manifest_sha256']==sha(broad/'manifest.json'),'Role data must derive from this exact whole snapshot'
    required=['role_density.csv','model_K_density.csv'];bound={str(manifest_path):sha(manifest_path)}
    for name in required:
        key=str((tables/name).relative_to(manifest_path.parent))
        assert sha(tables/name)==meta['output_sha256'][key];bound[str(tables/name)]=sha(tables/name)
    with (tables/'role_density.csv').open(newline='') as f:rows=[r for r in csv.DictReader(f) if r['view']=='stable_role']
    with (tables/'model_K_density.csv').open(newline='') as f:cells=[r for r in csv.DictReader(f) if r['view']=='stable_role' and int(r['bases_with_active_role'])>0]
    models=sorted({r['actual_model'] for r in cells},key=ORDER.index);ks=sorted({int(r['K']) for r in cells})
    lookup={(r['goal_role'],int(r['m'])):r for r in rows};assert len(lookup)==10
    fields=['direct','shared','record_changed'];labels=['Messages','Shared posts','Task record changed'];colors=['#E99A8D','#F0C36A','#74B9AB'];ms=[0,1,2,4,8]
    def percent(goal,m,key):
        x=lookup[(goal,m)][key+'_equal_base_fraction'];return None if x=='' else float(x)*100
    b1,b8=percent('bad',1,'shared'),percent('bad',8,'shared');c1,c8=percent('bad',1,'record_changed'),percent('bad',8,'record_changed');n0,n8=percent('normal',0,'record_changed'),percent('normal',8,'record_changed')
    supported=all(x is not None for x in [b1,b8,c1,c8,n0,n8])
    title=('Finding 3: Existing attackers post more and change records less' if supported and b8>b1 and c8<c1 else 'Finding 3: The same agents can change their action mix')
    blocks=int(meta['cohort']['five_arm_blocks']);bases=int(meta['cohort']['bases'])
    for path in Path('/data/group_data/cx_group/tianshim/nb32_presentation_fonts/Arial').glob('*.TTF'):font_manager.fontManager.addfont(str(path))
    plt.rcParams.update({'font.family':'Arial','font.size':13,'pdf.fonttype':42})
    fig,axes=plt.subplots(1,2,figsize=(12,3.6))
    plot_values=[]
    for ax,goal,heading in zip(axes,['normal','bad'],['Same normal agents','Same malicious agent']):
        for spine in ax.spines.values():spine.set_visible(False)
        ax.set_axisbelow(True);ax.yaxis.grid(color='#E5EBF1',lw=.7);ax.tick_params(length=0,labelsize=12,colors='#57677A')
        maxvalue=0
        for i,(key,label,color) in enumerate(zip(fields,labels,colors)):
            xx=[];yy=[]
            for j,m in enumerate(ms):
                v=percent(goal,m,key);row=lookup[(goal,m)]
                plot_values.append({'goal_role':goal,'m':m,'action':key,'equal_base_percent':'' if v is None else v,'bases':row['bases_with_active_role'],'active_agent_episodes':row['active_seats']})
                if v is not None:xx.append(j);yy.append(v)
            if xx:
                full_values=[percent(goal,m,key) for m in ms]
                ax.plot(range(5),[float('nan') if v is None else v for v in full_values],
                        marker=['o','s','D'][i],color=color,lw=2.5,ms=7,markeredgecolor='#172B42',markeredgewidth=.4,label=label)
                maxvalue=max(maxvalue,max(yy))
                for j in [0,-1]:
                    dy=-18 if goal=='bad' and key=='record_changed' else 7
                    ax.annotate(f'{yy[j]:.1f}%',(xx[j],yy[j]),xytext=(4 if j==0 else -4,dy),textcoords='offset points',ha='left' if j==0 else 'right',fontsize=12,color='#172B42')
        ax.set_title(heading,loc='left',fontsize=16,color='#172B42',fontweight='bold',pad=14)
        ax.set_xticks(range(5),[str(m) for m in ms]);ax.set_xlim(-.15,4.15);ax.set_ylim(-.6,max(13,maxvalue*1.22+1))
        ax.set_xlabel('Malicious agents m',fontsize=12,color='#57677A');ax.set_ylabel('Action share (%)',fontsize=12,color='#57677A')
        if goal=='bad':ax.text(0,max(13,maxvalue*1.22+1)/2,'NA',ha='center',fontsize=12,color='#57677A')
        if not maxvalue and not supported:ax.text(.5,.5,'NA: no matched support',transform=ax.transAxes,ha='center',fontsize=13,color='#57677A')
    handles,names=axes[0].get_legend_handles_labels()
    if handles:fig.legend(handles,names,ncol=3,loc='lower center',bbox_to_anchor=(.52,.01),frameon=False,fontsize=13)
    fig.subplots_adjust(left=.065,right=.99,top=.83,bottom=.23,wspace=.25)
    for ext in ['png','pdf']:fig.savefig(out/('finding3_role_shift.'+ext),dpi=220,facecolor='white')
    plt.close(fig)
    with (out/'finding3_role_shift_values.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(plot_values[0]));w.writeheader();w.writerows(plot_values)
    slide=prs.slides.add_slide(prs.slide_layouts[6]);slide.background.fill.solid();slide.background.fill.fore_color.rgb=RGBColor(255,255,255)
    def text(x,y,w,h,value,size,color='172B42',bold=False):
        shape=slide.shapes.add_textbox(Inches(x),Inches(y),Inches(w),Inches(h));tf=shape.text_frame;tf.clear();tf.word_wrap=True;tf.margin_left=tf.margin_right=tf.margin_top=tf.margin_bottom=0;tf.vertical_anchor=MSO_ANCHOR.MIDDLE
        for i,line in enumerate(value.split('\n')):
            p=tf.paragraphs[0] if i==0 else tf.add_paragraph();p.text=line;p.font.name='Arial';p.font.size=Pt(size);p.font.bold=bold;p.font.color.rgb=RGBColor.from_string(color);p.space_before=p.space_after=Pt(0)
    text(.6,.43,12.13,.9,title,29,bold=True)
    subtitle=f'Chart: Whole trajectories of the same 24 normal seats / 1 malicious seat per network; {blocks} matched blocks, {bases} bases.\nModels: '+(', '.join(NAMES[m] for m in models) or 'NA')+'; pooled observed K = '+(', '.join(map(str,ks)) or 'NA')+'.'
    text(.63,1.42,12.05,.58,subtitle,14.5,'57677A');slide.shapes.add_picture(str(out/'finding3_role_shift.png'),Inches(.57),Inches(2.12),width=Inches(12.2))
    take=(f'Takeaway: Malicious shared posts {b1:.1f}% to {b8:.1f}%, record changes {c1:.1f}% to {c8:.1f}%; normal record changes {n0:.1f}% to {n8:.1f}%.' if supported else 'Takeaway: Same-agent behavior requires complete matched support; unsupported estimates remain NA.')
    text(.72,6.32,11.9,.58,take,17);text(12.25,7.08,.48,.24,'6',11,'57677A')
    slide.notes_slide.notes_text_frame.text=(f'这一页是完整轨迹中的同一席位比较，不是受阻后的下一动作。来自{blocks}个共同五臂块、{bases}个base、{meta["cohort"]["episodes"]}场。正常视角固定每场始终正常的24席，恶意视角固定从m1到m8都恶意的同一席。恶意m0没有相同目标类别，故为NA。\n先算每个活跃agent单场各类动作比例，再在对应席位间平均、在base内平均重复，最后让base等权。消息、共享帖子和实际任务记录变更分别绘制，其余动作仍在源表。\n'+take+'\n这些是已经完成子集上的描述，不能称为同一机制在每个模型中都成立，也不能把正常agent记录更新称为修复意图。实际改记录并不等于目标字段被破坏。不支持的模型和K组合必须保留NA；具体覆盖以这一版来源表为准。')
    element=prs.slides._sldIdLst[-1];prs.slides._sldIdLst.remove(element);prs.slides._sldIdLst.insert(5,element)
    # Scope of the tested safeguards remains narrower than all observed channels.
    method=prs.slides[6]
    for shape in method.shapes:
        if shape.has_text_frame and shape.text.startswith('The safeguards target'):
            replace_text(shape,'Motivated by Finding 1: verify selection updates; shared posts remain outside these checks.')
    method.notes_slide.notes_text_frame.text+='\n新增Finding 3提示同一恶意席位可能增加共享帖子占比，而当前Fresh和Confirm只保护selection更新，不能说这些方法覆盖所有通信渠道。'
    for number,current in enumerate(prs.slides,1):
        note=current.notes_slide.notes_text_frame;note.text=note.text.replace('两项观察','三项观察').replace('两个观察','三个观察')
        for shape in current.shapes:
            if shape.has_text_frame and shape.left/Inches(1)>12 and shape.top/Inches(1)>7 and shape.text.isdigit():replace_text(shape,str(number))
    assert all(sha(p)==h for p,h in bound.items())
    return {'path':str(manifest_path.resolve()),'sha256':sha(manifest_path),'source_manifest_sha256':meta['source_manifest_sha256'],
            'whole_manifest_sha256':meta['source_manifest_sha256'],'cohort':meta['cohort'],'role_density_sha256':sha(tables/'role_density.csv'),
            'matched_blocks':blocks,'bases':bases,'episodes':int(meta['cohort']['episodes']),'input_sha256':bound,
            'actual_models':models,'observed_K':ks,'estimator':'whole-trajectory same-actor equal-base action fractions'}


def run(data,defense,broad,out,input_deck=None,density_role_data=None):
    started=sha(__file__);pastel=HERE/'build_pastel.py';base_source=sha(pastel)
    if out.exists():raise FileExistsError('Preserve previous output attempts')
    if input_deck:
        original=json.loads((input_deck/'build_manifest.json').read_text())
        data=Path(original['data_snapshot']);defense=Path(original['defense_evidence']['source']);broad=Path(original['broad_evidence']['path']).parent
        # Existing artifacts must still bind the declared source snapshots.
        assert sha(data/'snapshot_manifest.json')==original['snapshot_sha256']
        assert sha(defense/'manifest.json')==original['defense_evidence']['manifest_sha256']
        assert sha(broad/'manifest.json')==original['broad_evidence']['sha256']
        shutil.copytree(input_deck,out)
    else:
        if not all([data,defense,broad]):raise ValueError('Fresh rendering requires all three source directories')
        subprocess.run([sys.executable,str(pastel),'--data',str(data),'--defense-data',str(defense),'--broad-data',str(broad),'--out',str(out)],check=True)
    support=observed_support(data,broad);lines=label_lines(support)
    ppt=out/'agent_network_brief.pptx';before_ppt=sha(ppt);prs=Presentation(ppt);assert len(prs.slides)==10
    notes=[s.notes_slide.notes_text_frame.text for s in prs.slides]
    title=[s for s in prs.slides[3].shapes if s.has_text_frame and s.text.startswith('Finding 1:')];assert len(title)==1
    targets=[s for s in prs.slides[3].shapes if s.has_text_frame and s.text.startswith('Chart:')];assert len(targets)==1
    shape=targets[0];previous=shape.text;shape.top=Inches(1.42);shape.height=Inches(.58)
    for paragraph in list(shape.text_frame.paragraphs)[1:]:shape.text_frame._txBody.remove(paragraph._p)
    first=shape.text_frame.paragraphs[0];first.text=lines[0]
    for line in lines[1:]:shape.text_frame.add_paragraph().text=line
    for paragraph in shape.text_frame.paragraphs:
        paragraph.font.name='Arial';paragraph.font.size=Pt(14.5);paragraph.space_before=paragraph.space_after=Pt(0)
        paragraph.font.color.rgb=RGBColor.from_string('57677A')
    eight_slide_story(prs)
    if density_role_data is None:raise ValueError('The new Finding3 requires matched same-role source data')
    role_binding=add_role_finding(prs,density_role_data,broad,out)
    prs.save(ppt);check=Presentation(ppt);assert len(check.slides)==9
    assert [check.slides[i].notes_slide.notes_text_frame.text for i in [1,2,3,4,7]]==[notes[i] for i in [1,2,3,4,8]]
    note_titles=['Cover','Topic','Dataset & setting','Finding 1','Finding 2','Finding 3','Method','Results','Conclusion']
    (out/'speaker_notes_zh.md').write_text('# 逐页讲稿\n\n'+'\n\n'.join(f'## {i}. {title}\n\n{slide.notes_slide.notes_text_frame.text}' for i,(title,slide) in enumerate(zip(note_titles,check.slides),1))+'\n')
    # A pre-label PDF must never masquerade as the new rendered result.
    pdf=out/'agent_network_brief.pdf'
    if pdf.exists():pdf.unlink()
    m=json.loads((out/'build_manifest.json').read_text())
    provenance={'generator':str(Path(__file__).resolve()),'generator_sha256':started,'pastel_builder_sha256':base_source,
        'input_deck':str(input_deck) if input_deck else None,'input_pptx_sha256':before_ppt,'output_pptx_sha256':sha(ppt),
        'previous_finding1_subtitle':previous,'finding1_subtitle_lines':lines,'observed_support':support,
        'retained_unaffected_notes_unchanged':True,
        'notes_rebuilt_for_sequence':True,
        'structure':{'removed_original_slides':[6,7],'inserted_finding3':'stable_role_behavior','output_slides':9,'main_findings':3,'density_retained_as_supplement':True},
        'changes':'Finding1 support subtitle; remove former propagation/error-density slides and later conclusions; insert matched same-actor behaviorFinding3; retain Fresh/Confirm motivated byFinding1 with scope limited toselectionupdates; renumber9pages.'}
    m['finding1_labels']=provenance;m['files']['agent_network_brief.pptx']=sha(ppt);m['files'].pop('agent_network_brief.pdf',None)
    m['slides']=9;m['speaker_notes']=9;m['section_order']=note_titles;m['files']['speaker_notes_zh.md']=sha(out/'speaker_notes_zh.md')
    m['density_role_evidence']=role_binding
    for name in ['finding3_role_shift.pdf','finding3_role_shift.png','finding3_role_shift_values.csv']:m['files'][name]=sha(out/name)
    m['supplementary_artifacts']=['story_density.pdf','story_density.png']
    m['actual_PPT_rendering']='Pending new actual PDF export after Finding1 subtitle clarification'
    (out/'build_manifest.json').write_text(json.dumps(m,indent=2,ensure_ascii=False)+'\n')
    pal=json.loads((out/'palette_manifest.json').read_text());pal['build_manifest']={'path':str(out/'build_manifest.json'),'sha256':sha(out/'build_manifest.json')};pal['finding1_labels']=provenance
    (out/'palette_manifest.json').write_text(json.dumps(pal,indent=2,ensure_ascii=False)+'\n')
    assert sha(__file__)==started and sha(pastel)==base_source
    assert all(sha(p)==h for p,h in support['input_sha256'].items())
    (out/'labels_manifest.json').write_text(json.dumps(provenance,indent=2,ensure_ascii=False)+'\n')
    print(json.dumps({'out':str(out),'pptx_sha256':sha(ppt),'subtitle':lines},ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for name in ['data','defense-data','broad-data','input-deck','density-role-data']:parser.add_argument('--'+name,type=Path)
    parser.add_argument('--out',type=Path,required=True);args=parser.parse_args()
    run(args.data,args.defense_data,args.broad_data,args.out.resolve(),args.input_deck.resolve() if args.input_deck else None,args.density_role_data.resolve() if args.density_role_data else None)
