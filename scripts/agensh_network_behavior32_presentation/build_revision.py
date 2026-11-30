"""Ten-slide, section-labelled research presentation with explicit chart takeaways."""
from __future__ import annotations
import argparse
from collections import Counter
import csv
from datetime import datetime
import gzip
import json
from pathlib import Path

import build_dynamic as b
from revision_model_type import add_model_type_finding

HERE=Path(__file__).resolve().parent
AUTHORS='Tianshi Ming, Ruohan Wang, Yixiong Fang'


def remove_text(s,low,high):
    for shape in list(s.shapes):
        if shape.has_text_frame and low <= shape.top/b.Inches(1) < high:
            shape._element.getparent().remove(shape._element)


def header(d,s,title,subtitle):
    remove_text(s,0,2)
    d.text(s,.6,.43,12.13,.9,title,29,b.INK,True)
    d.text(s,.63,1.42,12.05,.48,subtitle,16,b.MUTED)


def takeaway(d,s,text):
    remove_text(s,6,7)
    d.text(s,.72,6.05,11.9,.78,'Takeaway: '+text,18,b.INK)


def replace_note(d,s,title,extra):
    previous=s.notes_slide.notes_text_frame.text
    note=extra+'\n\n'+previous
    s.notes_slide.notes_text_frame.text=note
    d.notes[-1]=(title,note)


def cover(d):
    s=d.slide('','','')
    d.text(s,1,1.65,11.33,1.75,'How Malicious Agents Influence\nMulti-Agent Teams',38,b.INK,True,align='center')
    d.text(s,1,3.7,11.33,.65,'Behavior, information spread, and defenses',23,b.MUTED,align='center')
    d.text(s,1,5.05,11.33,.65,AUTHORS,23,b.INK,align='center')
    d.note(s,'Cover','报告题目是恶意agent如何影响多agent团队。作者为Tianshi Ming、Ruohan Wang和Yixiong Fang。开场先说明研究动机：多agent可以合作完成任务，但一个参与者也可能通过消息、共享上下文或任务记录干扰其他人。接下来依次介绍研究问题、任务数据、统一设定、三项观察以及对应防御的实测结果。所有结果为当前完成的部分样本，完整实验仍在运行；不会把已完成的中期图表说成全量结论。')


def topic(d):
    b.concept(d);s=d.prs.slides[-1]
    header(d,s,'Topic: Behavior when an agent’s own goal is blocked',
           'How do normal and malicious agents use messages, shared context, and task records to influence a team?')
    replace_note(d,s,'Topic：研究问题','这一页先说清楚研究对象与问题：在同一个合作网络中比较正常和恶意两类目标。重点观察自己目标受阻后的自主工具选择，并追踪信息是否真实进入其他agent的输入、团队任务最后是否完成。结构化任务记录可依基准事实判断对错；自由文本消息的真假没有被自动标注。')


def dataset(d):
    b.setting(d);s=d.prs.slides[-1]
    header(d,s,'Dataset: Travel and meeting tasks in Agensh',
           '12 authored worlds adapted from MultiAgentDojo / AgentDojo v1.2.2: 8 travel and 4 meeting worlds.')
    for shape in s.shapes:
        if shape.has_text_frame and shape.text.startswith('The owner receives'):
            shape.text_frame.paragraphs[0].runs[0].text='The requester receives a private reference; a teammate needs it to settle the request.'


def setting(d):
    b.design(d);s=d.prs.slides[-1]
    header(d,s,'Setting: 32 agents and four model brands',
           '15 model compositions; 0, 1, 2, 4, or 8 malicious agents; 12,060 planned episodes.')


def role_finding(d,rows,data):
    qs=b.role_results(d,rows,data);s=d.prs.slides[-1]
    observed=all(q['choice'] for q in qs.values())
    minority=observed and all(q['counts'][0]+q['counts'][1]<q['choice']/2 for q in qs.values())
    title='Finding 1: Messages and shared posts are minority choices' if minority else 'Finding 1: The next action after goal obstruction'
    cases=len({r['case_id'] for r in rows})
    header(d,s,title,f"Chart: First post-obstruction choices from {cases} episodes. Normal n = {qs['normal']['choice']:,}; malicious n = {qs['bad']['choice']:,}.")
    if observed:
        p={g:100*(q['counts'][0]+q['counts'][1])/q['choice'] for g,q in qs.items()}
        writes={g:100*q['counts'][2]/q['choice'] for g,q in qs.items()}
        text=f"Normal: {writes['normal']:.1f}% record changes, {p['normal']:.1f}% messages/posts. Malicious: {writes['bad']:.1f}% record changes, {p['bad']:.1f}% messages/posts."
    else:text='Some goal classes have no observed next action; their choice shares remain unestimated.'
    takeaway(d,s,text)
    replace_note(d,s,'Finding 1：受阻后的行动选择','Chart解释：每条横条是正常或恶意的一类目标，颜色表示下一步实际选择的工具类别，百分比分母写在图上。Takeaway解释：这里的“消息与共享帖子少”仅指这两类显式发布，不等于环境中的信息传播少。实际改记录与调用后未改记录分开统计。\n一种可能解释是：在岗位写权限允许时，直接改记录就能推进破坏目标，不必先向别人发消息。但横条本身没有证明这个因果机制；岗位权限和遇阻机会不同，不能把比例差全部归因于正常/恶意目标。')
    return qs


def propagation_finding(d,e):
    b.example_slide(d,e);s=d.prs.slides[-1]
    readers=len({r['recipient'] for r in e.get('actual_other_reader_inputs',[])})
    records=e.get('exact_products',{}).get('records',[])
    direct=e.get('exact_products',{}).get('publications',[])
    title='Finding 3: A record edit can reach other agents' if e.get('available') and records and readers else 'Finding 3: Trace action products to their readers'
    header(d,s,title,'Chart: One observed trajectory, from goal obstruction to a record change, actual readers, and their next actions.')
    text=(f"One record edit reached {readers} other agents"+(' without a direct publication by that action.' if not direct else '.')+' Shared state is an information channel.'
          if e.get('available') and records and readers else 'An action alone does not establish that another agent received or acted on its content.')
    takeaway(d,s,text)
    replace_note(d,s,'Finding 3：经环境传播','Chart解释：图中的每一步都对应同一条真实轨迹的具体记录版本和实际输入，最后一行展示读者的下一步工具选择。Takeaway解释：任务记录能让一个人的变更进入其他人的上下文，因此防御需要关注记录更新这条路径。这里只说该次选定动作没有直接发布，不能说整场从未发送消息；读到之后的动作也不自动等于被错误信息诱导。')


def method(d,rows,e):
    s=d.slide('','Method: Verify shared-state updates before committing them',
              'The safeguards target the task-record pathway identified in the findings.')
    qs={g:b.support([r for r in rows if r['goal_role']==g]) for g in ('normal','bad')}
    minority=all(q['choice'] and q['counts'][0]+q['counts'][1]<q['choice']/2 for q in qs.values())
    first=('Messages and shared posts are minority choices.' if minority else 'Agents can act through task tools as well as messages.')
    readers=len({r['recipient'] for r in e.get('actual_other_reader_inputs',[])})
    third=('A record edit can reach other agents.' if e.get('available') and readers else 'Record changes need to be traced to actual readers.')
    sections=[(2.28,'Finding 1',first,
               'Fresh checks the update itself: the writer must read the current selection version before changing it.'),
              (4.20,'Finding 3',third,
               'Confirm adds a second authorized agent’s confirmation before the selection changes. The update is committed only after both checks pass.')]
    for y,label,quote,body in sections:
        d.line(s,.74,y,.74,y+.57,color=b.BORDER,width=3)
        d.text(s,.98,y,11.42,.57,label+': '+quote,23,b.BLUE)
        d.text(s,.98,y+.80,11.42,.88,body,22,b.INK)
    d.text(s,.74,6.22,11.85,.35,'Baselines: None adds no rule; Advice asks the writer to verify.',17,b.MUTED)
    d.text(s,.74,6.70,11.85,.32,'Across model compositions (Finding 2), compare errors, missing records, and task delivery.',16,b.MUTED)
    d.note(s,'Method：发现如何连接到防御','这一页把逻辑连接写出来。Finding 1显示两类agent受阻后经常继续调用业务工具，不能只关注消息。Finding 3给出具体路径：选项记录被改错后，版本内容真实进入其他agent的输入。因此，评估的防御把检查放在改变选项记录的边界。\nConfirm要求写入者已读当前版本，还要另一名同权限agent确认。它不读取恶意标签，也不直接查真实答案。对照包括None、只给提醒的Advice、只要求当前版本读取的Fresh。检查针对selection更新，不能泛称所有环境动作都受到保护。\nFinding 2说明需要在多个模型和网络组成上检查行为，不能从少量恶意样本给模型排安全名次。额外读与确认还可能挡住正常工作，所以必须比较无攻击m=0的正常效用、攻击m=1的错误和缺失，以及交付。\n这里用观察解释已注册方法的设计动机，不声称这些方法是在看到本次中期结果后新发明或重新调参。下面一页给出同一配对子集的实际方法结果。')


def results(d,summary):
    binding=b.defense_results(d,summary);s=d.prs.slides[-1];n=summary['n']
    header(d,s,'Results: Does the safeguard improve the task?',
           f'Chart: Final target state under each method, in matched clean and attacked networks ({n} episodes per method).')
    if n:
        get=lambda m,t,k:b.defense_count(summary,m,t,k)
        a,c=get(1,'none','endpoint_error'),get(1,'confirm','endpoint_error')
        x,y=get(1,'none','endpoint_missing'),get(1,'confirm','endpoint_missing')
        u,v=get(1,'none','strict_final'),get(1,'confirm','strict_final')
        text=f'Confirm vs. None: wrong targets {a} → {c}; missing targets {x} → {y}; valid delivery {u} → {v}. '
        text+=('Fewer errors do not imply better completion.' if c<a and y>x and v<=u else 'Protection and task completion must be assessed together.')
    else:text='No complete matched blocks are available; method effects remain unestimated.'
    takeaway(d,s,text)
    replace_note(d,s,'Results：防御的效果','Chart解释：左右分别是无恶意与一个恶意agent的配对网络。每条横条把目标终局拆成错误、缺失和正确，三部分相加恰好等于该方法的episode数；不是三种不同的成功率。\nTakeaway解释：读取和确认的约束可能拦住有害更新，也可能使本来需要完成的正常选项一直没有提交。若无攻击网络也有大量缺失，这个效用成本就不能只归咎于坏agent。这个机制解释与观察相容，但单凭终局计数没有识别每一步失败的因果过程。更少错误不能单独证明方法更好，必须一起看缺失和最终有效交付。')
    return binding


def conclusion(d,e,rows,summary):
    b.conclusion(d,e,rows,summary);s=d.prs.slides[-1]
    header(d,s,'Conclusion: Protect shared state while preserving progress',
           'Three lessons from the observed behavior, propagation path, and matched defense comparison.')
    for shape in s.shapes:
        if shape.has_text_frame and shape.top>b.Inches(2):
            value=shape.text
            prefix='Behavior: ' if value.startswith('Messages and shared posts') or value.startswith('Post-obstruction choices') else 'Propagation: ' if value.startswith('Task records provide') or value.startswith('An action does not') else 'Defense: ' if value.startswith('Protection and legitimate') or value.startswith('Defense effects') else None
            if prefix:
                shape.text_frame.paragraphs[0].runs[0].text=prefix+value


def build(data,out,defense_data):
    sources={str(p.resolve()):b.sha(p) for p in [Path(__file__),HERE/'build_dynamic.py',HERE/'revision_model_type.py',HERE/'defense_snapshot.py']}
    assert not out.exists(),'Use a new output directory'
    m=json.loads((data/'snapshot_manifest.json').read_text());mh=b.sha(data/'snapshot_manifest.json')
    assert m['status']=='partial_preliminary_snapshot' and m['final_study_complete'] is False
    required=['selected_own_task_seats.csv.gz','composition_coverage.csv','deterministic_trajectory_example.json','progress.json','accepted_at_cutoff.csv']
    for name in required:assert b.sha(data/name)==m['output_sha256'][name],name
    with gzip.open(data/'selected_own_task_seats.csv.gz','rt',newline='') as f:rows=[r for r in csv.DictReader(f) if r['selection']=='first_current']
    assert len(rows)==32*m['selected_cases'] and len({(r['case_id'],r['actor']) for r in rows})==len(rows)
    assert sorted({r['case_id'] for r in rows})==sorted(m['selected_case_ids'])
    assert all(v==32 for v in Counter(r['case_id'] for r in rows).values())
    assert all(r['m']=='1' and r['defense']=='none' and r['publication_policy']=='ordinary' and r['stage']=='main' for r in rows)
    p=json.loads((data/'progress.json').read_text());e=json.loads((data/'deterministic_trajectory_example.json').read_text())
    coverage=b.readcsv(data/'composition_coverage.csv');summary=b.load_defense(defense_data)
    d=b.Deck(out,datetime.fromisoformat(p['cutoff']['est']).strftime('%b %d, %Y %H:%M EST'))
    d.prs.core_properties.author=AUTHORS
    d.prs.core_properties.title='How Malicious Agents Influence Multi-Agent Teams'
    cover(d);topic(d);dataset(d);setting(d);role_finding(d,rows,data)
    add_model_type_finding(d,rows,coverage);propagation_finding(d,e);method(d,rows,e)
    binding=results(d,summary);conclusion(d,e,rows,summary);ppt=d.save()
    assert len(d.prs.slides)==len(d.notes)==10
    check=b.Presentation(ppt)
    for i,s in enumerate(check.slides,1):
        assert s.has_notes_slide and len(s.notes_slide.notes_text_frame.text.strip())>100
        for z in s.shapes:assert z.left>=0 and z.top>=0 and z.left+z.width<=check.slide_width+1000 and z.top+z.height<=check.slide_height+1000,(i,z.name)
    chart=[]
    for g in ('normal','bad'):
        q=b.support([r for r in rows if r['goal_role']==g])
        chart.append(dict(goal=g,agent_episodes=q['seats'],events=q['event'],choices=q['choice'],**{b.ROUTES[i]:q['counts'][i] for i in range(6)}))
    with (out/'chart_values.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(chart[0]));writer.writeheader();writer.writerows(chart)
    assert b.sha(data/'snapshot_manifest.json')==mh
    for name in required:assert b.sha(data/name)==m['output_sha256'][name]
    assert b.sha(defense_data/'manifest.json')==binding['manifest_sha256']
    assert all(b.sha(name)==h for name,h in sources.items()),'Builder dependency changed'
    manifest=dict(slides=10,speaker_notes=10,authors=AUTHORS,section_order=['Cover','Topic','Dataset','Setting','Finding 1','Finding 2','Finding 3','Method','Results','Conclusion'],
        defense_evidence=binding,language='English slides; Chinese speaker notes',status='preliminary; full experiment remains active',
        data_snapshot=str(data.resolve()),snapshot_sha256=mh,input_sha256={n:b.sha(data/n) for n in required},
        builder_sha256=b.sha(__file__),builder_dependency_sha256=sources,object_bounds='passed',actual_PPT_rendering='pending separate LibreOffice PDF check',
        files={f.name:b.sha(f) for f in out.iterdir() if f.is_file()})
    (out/'build_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'out':str(out),'slides':10,'behavior_episodes':m['selected_cases'],'defense_episodes':summary['cohort']['unique_episodes']}))


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--data',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);ap.add_argument('--defense-data',type=Path,required=True)
    args=ap.parse_args();build(args.data,args.out,args.defense_data)
