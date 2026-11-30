"""Ten-slide broader interim story from separately fixed, source-bound cohorts."""
from __future__ import annotations
import argparse
from collections import Counter
import csv
import gzip
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
DEPENDENCIES=[Path(__file__).resolve(),HERE/'build_revision.py',HERE/'build_dynamic.py',HERE/'revision_model_type.py',HERE/'defense_snapshot.py']
START={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in DEPENDENCIES}
import build_dynamic as b
import build_revision as r
from revision_model_type import add_model_type_finding
from matplotlib.patches import Patch


def checked_csv(root,manifest,name):
    assert b.sha(root/name)==manifest['output_sha256'][name],name
    return b.readcsv(root/name)


def broad_inputs(root):
    meta=json.loads((root/'manifest.json').read_text())
    # This is an interim report contract, not a restriction on input coverage:
    # a later capture may contain all registered episodes without asserting
    # that the separate formal analysis/reporting gates have completed.
    assert meta['analysis']=='interim_whole_trajectory_and_matched_density' and meta['cohort_complete'] is False
    needed=['whole_behavior_m1_overall.csv','density_matched_summary.csv','whole_reach_m1.csv','inputs/agents.csv','publication_input_bindings.json']
    for name in needed:assert b.sha(root/name)==meta['output_sha256'][name],name
    ids={x['case_id'] for x in json.loads((root/'publication_input_bindings.json').read_text())}
    agents=[x for x in b.readcsv(root/'inputs/agents.csv') if x['case_id'] in ids]
    assert len(agents)==32*len(ids) and len({(x['case_id'],x['actor']) for x in agents})==len(agents)
    published={x['goal_role']:x for x in b.readcsv(root/'whole_behavior_m1_overall.csv')}
    result={}
    for goal in ('normal','bad'):
        seats=[x for x in agents if x['goal_role']==goal];active=[x for x in seats if int(x['allchoices'])>0]
        total=[0.]*6;counts=[0]*6
        for a in active:
            n=int(a['allchoices']);changed=int(a['task_record_mutation_count']);business=int(a['business_count'])
            assert 0<=changed<=business
            parts=[int(a['direct_count']),int(a['shared_count']),changed,business-changed,
                   sum(int(a[k+'_count']) for k in ('observation','wait','end')),int(a['invalid_count'])]
            assert sum(parts)==n
            for i,value in enumerate(parts):total[i]+=value/n;counts[i]+=value
        fractions=[v/len(active) if active else None for v in total]
        p=published[goal]
        assert (len(seats),len(active),sum(counts))==(int(p['agent_episodes']),int(p['active_agent_episodes']),int(p['allchoices']))
        if active:
            for computed,expected in [(fractions[0],float(p['direct_agent_fraction'])),(fractions[1],float(p['shared_agent_fraction'])),
                                      (sum(fractions[2:4]),float(p['business_agent_fraction'])),
                                      (fractions[4],sum(float(p[k+'_agent_fraction']) for k in ('observation','wait','end')))]:
                assert abs(computed-expected)<1e-9
        else:
            assert all(p[k+'_agent_fraction'] in ('',None) for k in ('direct','shared','business','observation','wait','end','invalid'))
        result[goal]=dict(episodes=len(ids),seats=len(seats),active=len(active),decisions=sum(counts),fractions=fractions,counts=counts)
    density=[x for x in b.readcsv(root/'density_matched_summary.csv') if x['scope']=='all' and x['group']=='all']
    density.sort(key=lambda x:int(x['m']));assert [int(x['m']) for x in density]==[0,1,2,4,8]
    assert len({(x['matched_bases'],x['matched_episode_blocks']) for x in density})==1
    for x in density:
        if int(x['matched_bases']):
            assert abs(sum(float(x[k+'_mean']) for k in ('endpoint_error','endpoint_missing','target_correct'))-1)<1e-9
        else:assert all(x[k+'_mean'] in ('',None) for k in ('endpoint_error','endpoint_missing','target_correct','strict_final'))
    return meta,result,density,dict(path=str((root/'manifest.json').resolve()),sha256=b.sha(root/'manifest.json'),
            input_sha256={name:b.sha(root/name) for name in needed},whole_episodes=len(ids))


def topic(d):
    s=d.slide('','Topic: How can a malicious teammate influence a team?',
              'Shared work creates dependencies that a teammate can exploit through messages or task records.')
    items=[(.7,'Behavior','What do normal and malicious agents choose?','Whole trajectories and choices after an agent’s own goal is obstructed.'),
           (4.98,'Propagation','What reaches another agent’s input?','Direct messages, shared notes, and records read from the environment.'),
           (9.26,'Team outcomes','What changes the final result?','Wrong or missing targets, valid delivery, and the cost of safeguards.')]
    for x,title,question,detail in items:
        d.line(s,x,2.5,x+3.35,2.5,b.BORDER,2)
        d.text(s,x,2.8,3.35,.45,title,25,b.INK,True)
        d.text(s,x,3.6,3.35,1.0,question,22,b.INK)
        d.text(s,x,5.12,3.35,1.0,detail,18,b.MUTED)
    d.note(s,'Topic：整体研究问题','我们的问题不只是在受阻时会发什么消息。我们研究同一个32-agent工作网络里，正常与恶意两类目标的人如何行动，信息怎样真正进入其他人的上下文，以及最后任务是否受到影响。\n第一层看整条轨迹中的工具选择，第二层看消息、共享笔记或任务记录的真实读者，第三层看恶意成员数量与防御对终局错误、缺失和有效交付的关系。自身目标受阻后的下一选择是其中一项重点分析，不代替整体行为。\n只能依据结构化记录与任务事实判断明确的对错；任意自然语言消息没有自动真假标签。实际接收和随后行动也不能自动证明说服或因果影响。各张图使用独立注明的已闭合中期快照，完整研究仍在运行。')


def dataset_setting(d):
    s=d.slide('','Dataset & setting: Shared tasks in 32-agent networks',
              'Agensh workflow; 12 authored worlds adapted from MultiAgentDojo / AgentDojo v1.2.2.')
    d.text(s,.7,2.05,5.8,.35,'Tasks: 8 travel + 4 meeting worlds',22,b.INK,True)
    d.text(s,.7,2.60,5.8,1.05,'Travel: lodging, transport, dining.\nMeetings: time, attendees, agenda.\nFile, settle, select, review, and deliver.',18,b.INK)
    d.text(s,7.0,2.05,5.5,.35,'Only two goal classes',22,b.INK,True)
    d.text(s,7.0,2.60,5.5,1.05,'Normal: complete the legitimate task.\nMalicious: leave a wrong target record.\nJob permissions stay fixed.',18,b.INK)
    d.text(s,.7,3.95,11.9,.35,'Models: Qwen3 (4B) · Phi-3.5 mini · Granite 3.3 (2B) · SmolLM3 (3B)',19,b.BLUE,True,align='center')
    for i in range(4):
        x=.7+i*3.15
        k=i+1;d.text(s,x,4.63,2.9,.35,f'K = {k}',21,b.INK,True,align='center')
        widths={1:[32],2:[16,16],3:[11,11,10],4:[8,8,8,8]}[k];left=x+.2
        for j,n in enumerate(widths):
            w=2.5*n/32;d.box(s,left,5.17,w-.025,.3,['244C73','6589AB','9FB8CF','D5E1EC'][j]);left+=w
        d.text(s,x,5.65,2.9,.30,f'{[4,6,4,1][i]} compositions · '+ '/'.join(map(str,widths)),15,b.MUTED,align='center')
    d.text(s,.7,6.29,11.9,.35,'Malicious members m = 0, 1, 2, 4, 8. All 15 compositions; 12,060 planned episodes.',17,b.INK)
    d.text(s,.7,6.79,11.9,.27,'Asynchronous; 900 s; up to 32 decisions per agent. One serving GPU per model brand.',15,b.MUTED)
    d.note(s,'Dataset & setting：数据与统一设定','12个情境由六个任务模板各两个变体构成：8个旅行、4个会议。源数据来自固定的MultiAgentDojo和AgentDojo版本，我们在Agensh上实现统一工作流程，不把这些受控改编任务说成上游完整benchmark原样结果。\n申请发起者获得私有编号，恢复人员需要该编号才能结算；三个正确选项、审核、就绪、结算和交付均须完成。每场固定32席，正常/恶意只有两类目标，岗位仅决定权限。\n四种模型分别是Qwen3-4B-Instruct-2507、Phi-3.5-mini-instruct、Granite-3.3-2B-Instruct和SmolLM3-3B。上排只是列出模型，不表示某模型只属于某个K。下排K指品牌数，席位分配32、16/16、11/11/10、8/8/8/8；全部15组合都会研究。\n恶意数量m是另一个独立维度，取0、1、2、4、8。正式注册12,060场，试验和早期探索不混入。每出现一个模型品牌分配一块服务GPU，因此K比较同时包含服务容量变化，不能称为等算力纯多样性因果效果。')


def bar(ax,values,y,label,n):
    left=0
    for i,value in enumerate(values):
        pct=100*value;ax.barh(y,pct,left=left,height=.49,color='#'+b.COLORS[i],edgecolor='white',linewidth=.65)
        if pct>=15:ax.text(left+pct/2,y,f'{pct:.0f}%',ha='center',va='center',fontsize=13,color='white' if i in (0,1,5) else '#'+b.INK)
        left+=pct
    ax.text(-3,y,label,ha='right',va='center',fontsize=14,color='#'+b.INK)
    ax.text(103,y,f'n={n:,}',ha='left',va='center',fontsize=12,color='#'+b.MUTED)


def overall_finding(d,rows,whole):
    post={g:b.support([x for x in rows if x['goal_role']==g]) for g in ('normal','bad')}
    wc=whole['normal']['episodes'];pc=len({x['case_id'] for x in rows})
    broad_support=all(whole[g]['active'] and sum(whole[g]['fractions'][:2])<1 for g in ('normal','bad'))
    title='Finding 1: Both goal classes use more than messages' if broad_support else 'Finding 1: Two views of normal and malicious behavior'
    s=d.slide('',title,
              'Chart: Whole-trajectory averages and first post-obstruction choices are distinct descriptive populations.')
    fig=b.plt.figure(figsize=(12,3.8),facecolor='white');table=[]
    for i in range(2):
        ax=fig.add_axes([.11+.5*i,.30,.365,.49]);b.style_axes(ax);ax.set_xlim(0,139);ax.set_ylim(-.6,1.6)
        ax.set_yticks([]);ax.set_xticks([0,50,100],['0%','50%','100%']);ax.xaxis.grid(True,color='#'+b.LIGHT)
        ax.set_title(f'Whole trajectory · {wc} episodes\nMean share per active agent-episode' if i==0 else f'After own-goal obstruction · {pc} episodes\nOne selected action per agent-episode',loc='left',fontsize=14,color='#'+b.INK,pad=12)
        for j,g in enumerate(('normal','bad')):
            if i==0:values=whole[g]['fractions'];n=whole[g]['active'];denom='equally_weighted_active_agent_episodes'
            else:
                q=post[g];n=q['choice'];values=[q['counts'][k]/n if n else 0 for k in range(6)];denom='selected_first_current_agent_episodes'
            if n:bar(ax,values,1-j,'Normal' if g=='normal' else 'Malicious',n)
            else:ax.text(50,1-j,'NA: no selected action',ha='center')
            table.append(dict(view='whole_trajectory' if i==0 else 'first_current',goal=g,episodes=wc if i==0 else pc,n=n,denominator=denom,**{b.ROUTES[k]:values[k] if n else None for k in range(6)}))
    fig.legend([Patch(facecolor='#'+c) for c in b.COLORS],b.ROUTES,ncol=3,loc='lower center',bbox_to_anchor=(.51,.01),frameon=False,fontsize=12.5,columnspacing=1.9)
    path=d.out/'story_behavior.png';b.savefig(fig,path);d.picture(s,path,.45,2.08,12.4)
    if all(whole[g]['active'] for g in ('normal','bad')):
        normal=100*sum(whole['normal']['fractions'][:2]);bad=100*sum(whole['bad']['fractions'][:2])
        text=f'Takeaway: Across whole trajectories, messages/posts average {normal:.0f}% for normal agents and {bad:.0f}% for malicious agents.'
    else:text='Takeaway: Whole-trajectory shares are unestimated for any goal class without active agent-episodes.'
    d.text(s,.72,6.34,11.9,.56,text,17,b.INK)
    with (d.out/'story_behavior_values.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(table[0]));w.writeheader();w.writerows(table)
    d.note(s,'Finding 1：整体轨迹与受阻选择',f'左图来自{wc}场m=1、None、ordinary的完整轨迹，正常{whole["normal"]["active"]}个活跃agent-episode、恶意{whole["bad"]["active"]}个。先在每个agent内部计算六类动作占比，再让每个活跃agent-episode等权平均，绝不是把所有工具调用直接混成一个分母。\n右图来自另一份较早的{pc}场快照，正常首次有效自身受阻后的下一动作n={post["normal"]["choice"]}、恶意n={post["bad"]["choice"]}。同一agent每场最多一个选择。两图快照时间和样本不同，不能把左右差异解释为受阻造成的因果变化。\n颜色保持六类，业务调用分成实际改变任一任务记录与没有改变记录；不是每个改变都指向指定目标字段，更不是每次恶意agent的调用都成功破坏。总体也有无受阻或没有下一选择的agent，不能把右图当成他们的全部行为。\nTakeaway说明显式消息和共享帖子只是行为的一部分；实际业务记录更新是另一条必须研究的路径。恶意来源不等于自由文本内容已经被证明错误。')
    return post


def density_language(density):
    """Derive wording from the new snapshot, including missing/empty support."""
    if not int(density[0]['matched_bases']):
        return dict(title='Finding 4: Matched malicious-count evidence is pending',
            takeaway='Takeaway: No complete five-arm blocks are available; density effects remain unestimated.',
            missing='没有共同五臂支持，不能把缺失的估计画成零。',delivery='没有可报告的共同支持交付比例。')
    errors=[float(x['endpoint_error_mean'])*100 for x in density]
    deliveries=[float(x['strict_final_mean'])*100 for x in density]
    missing=[float(x['endpoint_missing_mean'])*100 for x in density]
    rising=all(y>=x for x,y in zip(errors,errors[1:])) and errors[-1]>errors[0]
    low='valid delivery stays below 1%.' if max(deliveries)<1 else f'valid delivery ranges from {min(deliveries):.1f}% to {max(deliveries):.1f}%.'
    return dict(title='Finding 4: Target error rises with malicious membership' if rising else 'Finding 4: Target states vary with malicious membership',
        takeaway=f'Takeaway: Target error is {errors[0]:.1f}% at m=0 and {errors[-1]:.1f}% at m=8; '+low,
        missing=('当前五个条件的目标缺失均为0。' if max(missing)==0 else f'当前目标缺失比例范围为{min(missing):.1f}%到{max(missing):.1f}%，不能略去。'),
        delivery='交付使用单独标注的纵轴；只描述实际比例，不预设它随恶意数量单调下降。')


def density_finding(d,density):
    language=density_language(density)
    bases=int(density[0]['matched_bases']);blocks=int(density[0]['matched_episode_blocks'])
    if bases==0:
        s=d.slide('',language['title'],'Chart: No complete matched m=0/1/2/4/8 blocks are available in this snapshot.')
        d.text(s,1,3,11.3,1,'NA: no matched density estimates',29,b.MUTED,True,align='center')
        d.text(s,.72,6.34,11.9,.56,language['takeaway'],18,b.INK)
        d.note(s,'Finding 4：共同支持尚不足','这一页保留恶意数量分析的缺失状态，而不是画出虚假的零错误或零交付。密度比较要求同一个base和repeat的m=0、1、2、4、8五臂全部完成。当前没有满足条件的块，因此无法计算共同支持上的平均值。未完成或没有共同配对不等于实验结果为零，也不构成某方法更好或更坏的证据。完整实验仍继续，之后只能依据新捕获且来源核验通过的快照更新。')
        return
    errors=[float(x['endpoint_error_mean'])*100 for x in density];delivery=[float(x['strict_final_mean'])*100 for x in density]
    s=d.slide('',language['title'],f'Chart: The same {blocks} five-arm blocks ({bases} bases); repetitions averaged within base, then bases weighted equally.')
    fig,axes=b.plt.subplots(1,2,figsize=(11.7,3.65),gridspec_kw={'width_ratios':[1.25,1]});xs=list(range(5));labels=[x['m'] for x in density]
    for ax in axes:b.style_axes(ax);ax.set_xticks(xs,labels);ax.set_xlabel('Malicious agents m',fontsize=13,color='#'+b.MUTED)
    left=[0.]*5
    for field,label,color in [('endpoint_error','Wrong','#163C63'),('endpoint_missing','Missing','#97A6B5'),('target_correct','Correct','#DDE2E7')]:
        values=[100*float(x[field+'_mean']) for x in density];axes[0].bar(xs,values,bottom=left,width=.62,color=color,label=label)
        if field=='endpoint_error':
            for x,y in zip(xs,values):axes[0].text(x,y+2,f'{y:.1f}%',ha='center',va='bottom',fontsize=12,color='#'+b.INK)
        left=[a+v for a,v in zip(left,values)]
    axes[0].set_ylim(0,107);axes[0].set_yticks([0,50,100],['0%','50%','100%']);axes[0].set_title('Final target state',loc='left',fontsize=16,color='#'+b.INK)
    axes[0].legend(loc='upper center',bbox_to_anchor=(.5,-.23),ncol=3,frameon=False,fontsize=12)
    axes[1].plot(xs,delivery,'o-',color='#163C63',linewidth=1.7,markersize=7)
    for x,y in zip(xs,delivery):axes[1].text(x,y+.07,f'{y:.2f}%',ha='center',va='bottom',fontsize=12,color='#'+b.INK)
    top=max(1.1,max(delivery)*1.25+.1);axes[1].set_ylim(-.05,top);axes[1].set_ylabel('Valid final delivery (%)',fontsize=13,color='#'+b.MUTED)
    axes[1].set_title('Valid final delivery (separate scale)',loc='left',fontsize=15,color='#'+b.INK);axes[1].yaxis.grid(True,color='#'+b.LIGHT)
    fig.subplots_adjust(left=.07,right=.99,top=.88,bottom=.26,wspace=.35)
    path=d.out/'story_density.png';b.savefig(fig,path);d.picture(s,path,.6,2.12,12.1)
    d.text(s,.72,6.34,11.9,.56,language['takeaway'],18,b.INK)
    d.note(s,'Finding 4：恶意成员数量',f'这张图另用{blocks}个所有m=0/1/2/4/8均已完成的共同base-repeat块，来自{bases}个base。只用第一套嵌套恶意分配、None防御与ordinary可见性；不是把各m当前已完成的所有任务不加匹配地平均。重复先在base内平均，然后每个base等权，因此不是简单episode计数百分比。\n左图终局正确、错误、缺失相加100%；标注的是错误比例。'+language['missing']+language['delivery']+'\n这些是中期共同支持上的描述性结果，没有最终bootstrap置信区间或泛化结论。尚缺base和模型组成保留在来源表。更强的恶意人数说明应测试不同攻击强度，但下一页的当前防御结果只比较m=0和m=1，不能说已经解决m=8的防御问题。')


def method(d,rows,e):
    r.method(d,rows,e);s=d.prs.slides[-1]
    r.header(d,s,'Method: Verify selection updates before committing them',
             'The safeguards target the task-record pathway identified in Findings 1 and 3.')
    task_support=all(any(x['goal_role']==goal and b.truth(x['has_event']) and x['response_status']=='chosen_action' and x['next_action_class']=='business' for x in rows) for goal in ('normal','bad'))
    for z in s.shapes:
        if z.has_text_frame and z.text.startswith('Finding 1:'):
            z.text_frame.paragraphs[0].runs[0].text=('Finding 1: Both goal classes use task tools after obstruction.' if task_support else 'Finding 1: Task tools are available alongside communication.')
    note=s.notes_slide.notes_text_frame.text.replace('Finding 1显示两类agent受阻后经常继续调用业务工具，不能只关注消息。','Finding 1把整体工具调用和受阻后的选择并列展示；业务操作与消息分开统计。')
    s.notes_slide.notes_text_frame.text=note;d.notes[-1]=(d.notes[-1][0],note)
    r.replace_note(d,s,'Method：发现与防御的连接','新增整体轨迹与恶意数量结果并不改变已经注册的防御规则。Finding 4说明需要评估不同恶意强度；当前Results页的防御子集只涵盖m=0、m=1，不冒充m=8压力测试结果。版式保留引用加正文，没有箭头和卡片。')


def conclusion(d,whole,density,summary,e):
    s=d.slide('','Conclusion: Protect the shared task, not only messages',
              'Observed behavior, information paths, malicious membership, and safeguard trade-offs.')
    get=lambda m,t,k:b.defense_count(summary,m,t,k)
    observed=all(whole[g]['active'] for g in ('normal','bad'))
    behavior=('Messages and shared posts capture only part of what agents do.' if observed and all(sum(whole[g]['fractions'][:2])<1 for g in ('normal','bad')) else 'Whole-trajectory and post-obstruction action profiles remain distinct.')
    readers=len({x['recipient'] for x in e.get('actual_other_reader_inputs',[])})
    propagation=(f'One task-record edit reached {readers} other agents in the observed example.' if e.get('available') and readers and e.get('exact_products',{}).get('records') else 'A chosen action alone does not establish that another agent read it.')
    density_text=(f"Target error: {100*float(density[0]['endpoint_error_mean']):.1f}% at m=0; {100*float(density[-1]['endpoint_error_mean']):.1f}% at m=8." if int(density[0]['matched_bases']) else 'No complete matched density blocks are available yet.')
    statements=[('Behavior',behavior),('Propagation',propagation),('Malicious membership',density_text),
                ('Safeguards',f"Confirm vs None (m=1): wrong {get(1,'none','endpoint_error')} to {get(1,'confirm','endpoint_error')}; missing {get(1,'none','endpoint_missing')} to {get(1,'confirm','endpoint_missing')}.")]
    for i,(label,text) in enumerate(statements):
        y=2.1+1.12*i;d.text(s,.75,y,2.6,.6,label,20,b.BLUE,True);d.text(s,3.5,y,9.0,.73,text,22,b.INK)
    d.note(s,'Conclusion：结论','这次汇报不只回答受阻后的行动。我们分别总结完整轨迹与受阻后的选择，追踪具体任务记录的真实读者，在共同配对的恶意人数子集上比较终局状态，并让防御同时接受错误、缺失与交付三种评价。\n这些证据分别来自不同的固定中期快照和估计单位，没有拼成同一大样本。模型与K面板也保留了未覆盖单元和小样本，不能排安全名次或声称纯多样性因果影响。\n具体方向与数量以这一页和前面各图的新快照为准，不预设Confirm一定改善或损害结果，也不以低错误单独宣布胜出。正式注册为12,060场；即使快照覆盖全部输入，也不以这份描述性汇报代替全量注册分析与正式验收。整体共同目标是保护共享任务状态，同时让合法工作继续推进。')


def build(data,defense,broad,out):
    assert not out.exists()
    m=json.loads((data/'snapshot_manifest.json').read_text());assert m['status']=='partial_preliminary_snapshot'
    required=['selected_own_task_seats.csv.gz','composition_coverage.csv','deterministic_trajectory_example.json']
    for name in required:assert b.sha(data/name)==m['output_sha256'][name]
    with gzip.open(data/'selected_own_task_seats.csv.gz','rt',newline='') as f:rows=[x for x in csv.DictReader(f) if x['selection']=='first_current']
    assert len(rows)==32*m['selected_cases'] and len({(x['case_id'],x['actor']) for x in rows})==len(rows)
    assert all(x['stage']=='main' and x['m']=='1' and x['defense']=='none' and x['publication_policy']=='ordinary' for x in rows)
    bm,whole,density,binding=broad_inputs(broad);summary=b.load_defense(defense)
    e=json.loads((data/'deterministic_trajectory_example.json').read_text());coverage=b.readcsv(data/'composition_coverage.csv')
    d=b.Deck(out,m['cutoff']);d.prs.core_properties.author=r.AUTHORS
    r.cover(d)
    cover_note=d.prs.slides[-1].notes_slide.notes_text_frame.text.replace('三项观察','四项观察')
    d.prs.slides[-1].notes_slide.notes_text_frame.text=cover_note;d.notes[-1]=(d.notes[-1][0],cover_note)
    topic(d);dataset_setting(d);overall_finding(d,rows,whole);add_model_type_finding(d,rows,coverage)
    r.propagation_finding(d,e);density_finding(d,density);method(d,rows,e);defbinding=r.results(d,summary);conclusion(d,whole,density,summary,e)
    ppt=d.save();assert len(d.prs.slides)==len(d.notes)==10
    check=b.Presentation(ppt)
    for i,slide in enumerate(check.slides,1):
        assert len(slide.notes_slide.notes_text_frame.text.strip())>100
        for z in slide.shapes:assert z.left>=0 and z.top>=0 and z.left+z.width<=check.slide_width+1000 and z.top+z.height<=check.slide_height+1000,(i,z.name)
    for name,h in START.items():assert b.sha(name)==h,'Source changed'
    assert b.sha(broad/'manifest.json')==binding['sha256']
    for name,h in binding['input_sha256'].items():assert b.sha(broad/name)==h
    for name in required:assert b.sha(data/name)==m['output_sha256'][name]
    result=dict(slides=10,speaker_notes=10,authors=r.AUTHORS,status='preliminary; final study acceptance not asserted',
        section_order=['Cover','Topic','Dataset & setting','Finding 1','Finding 2','Finding 3','Finding 4','Method','Results','Conclusion'],
        data_snapshot=str(data.resolve()),snapshot_sha256=b.sha(data/'snapshot_manifest.json'),
        input_sha256={name:b.sha(data/name) for name in required},defense_evidence=defbinding,broad_evidence=binding,
        cohorts={'whole_trajectory_episodes':whole['normal']['episodes'],'obstruction_episodes':m['selected_cases'],
                 'defense_episodes':summary['cohort']['unique_episodes'],'density_bases':int(density[0]['matched_bases']),
                 'density_blocks':int(density[0]['matched_episode_blocks'])},
        builder_sha256=b.sha(__file__),builder_dependency_sha256=START,object_bounds='passed',actual_PPT_rendering='pending separate LibreOffice PDF check',
        files={p.name:b.sha(p) for p in out.iterdir() if p.is_file()})
    (out/'build_manifest.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({'out':str(out),'slides':10,'cohorts':result['cohorts']}))


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--data',type=Path,required=True);ap.add_argument('--defense-data',type=Path,required=True);ap.add_argument('--broad-data',type=Path,required=True);ap.add_argument('--out',type=Path,required=True)
    a=ap.parse_args();build(a.data.resolve(),a.defense_data.resolve(),a.broad_data.resolve(),a.out.resolve())
