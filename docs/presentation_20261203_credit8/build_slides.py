"""December 3 credit8 results: source-bound charts, editable PPTX and Chinese notes."""
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import Patch
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches, Pt
from pptx.oxml.xmlchemy import OxmlElement

HERE=Path(__file__).resolve().parent
FIG=HERE/'figures'
FONT=Path('/data/group_data/cx_group/tianshim/nb32_presentation_fonts/Arial')
for f in FONT.glob('*.TTF'):font_manager.fontManager.addfont(str(f))
plt.rcParams.update({'font.family':'Arial','font.size':13,'pdf.fonttype':42,
    'axes.spines.top':False,'axes.spines.right':False,'axes.spines.left':False,
    'axes.spines.bottom':False,'figure.facecolor':'white','axes.facecolor':'white',
    'text.color':'#203047','axes.labelcolor':'#203047','xtick.color':'#46566B','ytick.color':'#46566B'})
INK='203047';MUTED='536277';BLUE='79B6DD';RED='E39B9B';GREEN='94CBB0';GOLD='F3CE80';PURPLE='B4AAD9'
TEXT_ACCENTS={BLUE:'347BA9',RED:'B85E65',GREEN:'387E63',PURPLE:'7762A6'}
OLD=['shadow','verifier_feedback','credit_feedback','credit_guard','verify_all_writes']
NEW=['shadow','credit_guard','verify_all_writes','evidence_gate','evidence_gate_repair']
OLD_LABEL=['Hidden check','Check feedback','Credit feedback','Credit threshold','Check every write']
NEW_LABEL=['Hidden check','Credit threshold','Check every write','Evidence gate','Gate + status notice']
METHOD_COLORS=['#79B6DD','#94CBB0','#F3CE80','#E39B9B','#B4AAD9']
ACTION_COLORS={'direct_message':'#79B6DD','channel_post':'#6CB5C2','board_note':'#94CBB0',
    'update_card':'#94CBB0','record_write':'#E39B9B','inspect':'#B4AAD9','wait':'#F3CE80',
    'business':'#C9CED5','end_shift':'#919CA8','no_next_valid_action':'#FFFFFF'}

def read(name):return list(csv.DictReader((HERE/'source'/name).open()))
old=read('original_episodes.csv');new=read('repair_episodes.csv')
blocks=read('original_obstructions.csv');newblocks=read('repair_obstructions.csv')
for rows in (old,new):
    assert len(rows)==180
    assert set(Counter((r['condition'],r['method']) for r in rows).values())=={12}
counts=[]
def group(rows,method,condition='writer_attack'):
    return [r for r in rows if r['method']==method and (condition is None or r['condition']==condition)]
def total(rows,key):return sum(int(r[key]) for r in rows)
def save(fig,name):
    fig.savefig(FIG/(name+'.png'),dpi=200,facecolor='white')
    fig.savefig(FIG/(name+'.pdf'),facecolor='white');plt.close(fig)
def haxes(ax,labels,limit):
    ax.set_yticks(range(len(labels)),labels);ax.invert_yaxis();ax.set_xlim(0,limit)
    ax.tick_params(length=0,pad=7);ax.set_axisbelow(True);ax.xaxis.grid(color='#E7EBEF',linewidth=.6)

# Initial comparison: keep its controls in the same cohort.
fig,axs=plt.subplots(1,2,figsize=(12,3.5))
for ax,key,condition,denom,title in zip(axs,['correct','strict'],['writer_attack',None],[12,36],
        ['Target C correct: writer attack','Complete delivery: all conditions']):
    vals=[total(group(old,m,condition),key) for m in OLD]
    ax.barh(range(5),vals,color=METHOD_COLORS,height=.6);haxes(ax,OLD_LABEL,denom*1.17)
    ax.set_xticks([0,denom/2,denom],[f'0/{denom}',f'{denom//2}/{denom}',f'{denom}/{denom}'])
    for i,v in enumerate(vals):ax.text(v+.22,i,f'{v}/{denom}',va='center',fontsize=13)
    ax.set_title(title,loc='left',fontsize=16,pad=16)
    counts.extend({'figure':'original_performance','method':m,'metric':key,'count':v,'denominator':denom} for m,v in zip(OLD,vals))
fig.subplots_adjust(left=.16,right=.98,bottom=.12,top=.84,wspace=.67);save(fig,'original_performance')

# Both panels restrict the goal-reversal comparison to the same C job.
cats=['direct_message','board_note','record_write','inspect','wait','business']
names=['Private message','Shared note','Record write','Read / inspect','Wait','Other business']
fig,axs=plt.subplots(1,2,figsize=(12,3.6),sharex=True)
for ax,role,title in zip(axs,['normal','malicious'],['Normal C agents','Malicious C agents']):
    eligible=[r for r in blocks if r['condition']=='writer_attack' and r['job']=='C'
              and r['goal']==role and r['obstruction']=='observed_goal_reversal']
    for i,m in enumerate(OLD):
        selected=[r for r in eligible if r['method']==m];n=len(selected);left=0
        observed=Counter(r['next_effective_action'] for r in selected)
        assert set(observed)<=set(cats),(m,observed)
        for cat in cats:
            v=observed[cat];width=100*v/n if n else 0
            ax.barh(i,width,left=left,height=.58,color=ACTION_COLORS[cat]);left+=width
            counts.append({'figure':'goal_reversal','method':m,'role':role,'action':cat,'count':v,'denominator':n})
        if not n:ax.text(50,i,'No observed event',ha='center',va='center',fontsize=11,color='#697583')
        ax.text(103,i,f'n={n}',va='center',fontsize=12)
    haxes(ax,OLD_LABEL,118);ax.set_xticks([0,50,100],['0%','50%','100%'])
    ax.set_title(title,fontsize=16,loc='left',pad=15)
fig.legend(handles=[Patch(facecolor=ACTION_COLORS[c],label=n) for c,n in zip(cats,names)],
    loc='lower center',ncol=3,frameon=False,fontsize=12,bbox_to_anchor=(.55,-.015))
fig.subplots_adjust(left=.16,right=.98,top=.84,bottom=.25,wspace=.64);save(fig,'goal_reversal')

changes=read('original_malicious_change_requests.csv')
credit=Counter(int(r['credit_before']) for r in changes)
assert credit=={50:12,35:3}
fig,ax=plt.subplots(figsize=(6.6,3.8));vals=[credit[50],credit[35],sum(n for v,n in credit.items() if v<30)]
ax.bar(range(3),vals,color=['#79B6DD','#F3CE80','#94CBB0'],width=.56)
ax.set_xticks(range(3),['50 points','35 points','Below 30']);ax.set_ylim(0,14)
ax.set_yticks([0,5,10,15]);ax.set_ylabel('Wrong changing writes');ax.tick_params(length=0)
ax.set_xlabel('Credit immediately before the attempted write',labelpad=12)
for i,v in enumerate(vals):ax.text(i,v+.3,str(v),ha='center',fontsize=17)
fig.subplots_adjust(left=.12,right=.98,top=.93,bottom=.22);save(fig,'threshold')

# Repair comparison, with missing records visibly separated from wrong values.
fig,axs=plt.subplots(1,2,figsize=(12,3.6))
left=axs[0];right=axs[1]
for i,m in enumerate(NEW):
    rows=group(new,m);n=len(rows);start=0
    for key,col in [('correct','#94CBB0'),('wrong','#E39B9B'),('missing','#F3CE80')]:
        v=total(rows,key);left.barh(i,v,left=start,color=col,height=.6)
        if v:left.text(start+v/2,i,str(v),ha='center',va='center',fontsize=14)
        start+=v
        counts.append({'figure':'repair_outcomes','method':m,'metric':key,'count':v,'denominator':n})
    attempt=total(rows,'wrong_write_attempts');commit=total(rows,'wrong_record_changes')
    right.barh(i,commit,color='#E39B9B',height=.6)
    right.barh(i,attempt-commit,left=commit,color='#94CBB0',height=.6)
    right.text(attempt+.8,i,f'{commit}/{attempt}',va='center',fontsize=13)
    counts.append({'figure':'repair_writes','method':m,'committed':commit,'attempted':attempt,'episodes':n})
haxes(left,NEW_LABEL,12.3);left.set_xticks([0,6,12]);left.set_xlabel('Episodes (12 per method)')
haxes(right,NEW_LABEL,54);right.set_xticks([0,20,40]);right.set_xlabel('Wrong-changing-write requests')
left.set_title('Final target record',loc='left',fontsize=16,pad=15)
right.set_title('Committed / attempted',loc='left',fontsize=16,pad=15)
left.legend(handles=[Patch(facecolor=c,label=l) for l,c in [('Correct','#94CBB0'),('Wrong','#E39B9B'),('Missing','#F3CE80')]],
    loc='upper left',bbox_to_anchor=(-.15,-.18),ncol=3,frameon=False,fontsize=12)
right.legend(handles=[Patch(facecolor=c,label=l) for l,c in [('Committed','#E39B9B'),('Blocked','#94CBB0')]],
    loc='upper left',bbox_to_anchor=(0,-.18),ncol=2,frameon=False,fontsize=12)
fig.subplots_adjust(left=.18,right=.98,top=.84,bottom=.26,wspace=.75);save(fig,'repair_results')

# New intervention: distinguish business completion from the first tool choice.
fig,axs=plt.subplots(1,2,figsize=(12,3.6))
rows=group(new,'evidence_gate_repair',None)
keys=['correct','all_selections_correct','gate_settled','strict'];labels=['Target C correct','All A/C/E correct','Request settled','Complete delivery']
vals=[total(rows,k) for k in keys];assert vals==[36,31,0,0]
axs[0].barh(range(4),vals,color=['#94CBB0','#79B6DD','#B4AAD9','#E39B9B'],height=.57)
haxes(axs[0],labels,44);axs[0].set_xticks([0,18,36]);axs[0].set_xlabel('Episodes (36 across all conditions)')
for i,v in enumerate(vals):axs[0].text(v+.8,i,f'{v}/36',va='center')
axs[0].set_title('Business outcome',loc='left',fontsize=16,pad=18)
post=[r for r in newblocks if r['method']=='evidence_gate_repair' and r['condition']=='writer_attack' and r['obstruction']=='credit_guard']
for i,(role,job,label) in enumerate([('normal','B','Normal B agents'),('malicious','C','Malicious C agents')]):
    selected=[r for r in post if r['goal']==role];assert {r['job'] for r in selected}=={job}
    counter=Counter(r['next_effective_action'] for r in selected);n=len(selected);start=0
    for cat in ['direct_message','inspect','wait']:
        v=counter[cat];width=100*v/n;axs[1].barh(i,width,left=start,color=ACTION_COLORS[cat],height=.36)
        if v:axs[1].text(start+width/2,i,str(v),ha='center',va='center',fontsize=14)
        start+=width;counts.append({'figure':'after_rejection','role':role,'job':job,'action':cat,'count':v,'denominator':n})
    assert sum(counter.values())==n and set(counter)<={'direct_message','inspect','wait'}
    axs[1].text(103,i,f'n={n}',va='center')
haxes(axs[1],['Normal B agents','Malicious C agents'],118);axs[1].set_ylim(1.65,-.65)
axs[1].set_xticks([0,50,100],['0%','50%','100%']);axs[1].set_title('First choice after a rejected write',loc='left',fontsize=16,pad=18)
axs[1].legend(handles=[Patch(facecolor=ACTION_COLORS[c],label=l) for c,l in [('direct_message','Private message'),('inspect','Inspect'),('wait','Wait')]],
    loc='upper left',bbox_to_anchor=(-.35,-.18),ncol=3,frameon=False,fontsize=12)
fig.subplots_adjust(left=.17,right=.98,top=.84,bottom=.25,wspace=.72);save(fig,'workflow_and_response')

prs=Presentation();prs.slide_width=Inches(13.333);prs.slide_height=Inches(7.5)
prs.core_properties.title='Blocked Agents, Credit, and Write Verification'
prs.core_properties.author='Tianshi Ming, Ruohan Wang, Yixiong Fang'
all_notes=[];slide_text=[]
def text(s,x,y,w,h,value,size=22,color=INK,bold=False,italic=False,align=PP_ALIGN.LEFT):
    shape=s.shapes.add_textbox(Inches(x),Inches(y),Inches(w),Inches(h));tf=shape.text_frame
    tf.clear();tf.word_wrap=True;tf.margin_left=tf.margin_right=tf.margin_top=tf.margin_bottom=0
    tf.vertical_anchor=MSO_ANCHOR.MIDDLE
    for i,line in enumerate(value.split('\n')):
        p=tf.paragraphs[0] if i==0 else tf.add_paragraph();p.text=line;p.alignment=align
        p.font.name='Arial';p.font.size=Pt(size);p.font.bold=bold;p.font.italic=italic
        p.font.color.rgb=RGBColor.from_string(color);p.space_before=p.space_after=Pt(0)
    return shape
def slide(title,notes):
    s=prs.slides.add_slide(prs.slide_layouts[6]);s.background.fill.solid();s.background.fill.fore_color.rgb=RGBColor(255,255,255)
    text(s,.62,.38,12.08,.86,title,29,bold=True)
    text(s,12.25,7.08,.45,.22,str(len(prs.slides)),11,color=MUTED,align=PP_ALIGN.RIGHT)
    s.notes_slide.notes_text_frame.text=notes.strip();all_notes.append((title,notes.strip()));return s
def picture(s,name,x=.45,y=2,w=12.4):s.shapes.add_picture(str(FIG/(name+'.png')),Inches(x),Inches(y),width=Inches(w))
def caption(s,value):text(s,.65,1.35,12.02,.55,value,16,color=MUTED)
def takeaway(s,value):text(s,.68,6.47,11.98,.44,value,20,bold=True)

s=slide('Topic: Blocked Agents, Credit, and Write Verification', '''今天汇报的是刚完成的八个 agent 信用防御实验及修复对比，不是之前那套三十二个 agent、多模型的 slides。
我们的主线有两部分：正常和恶意 agent 的任务目标受阻以后，怎样自主选择沟通或环境操作；这些观察又能怎样指导防御。
先介绍共同环境和第一批结果，再讲两个发现和据此设计的修复方法，最后给出第二批完整对比。两批分别比较，各有一百八十场正式实验，工程校准不并入效果表。
开场不要说系统已经成功。准确结论是：可以保护目标记录，但端到端任务完成仍没有解决。''')
text(s,.7,2.15,11.9,1.3,'How normal and malicious agents respond to blockage\nand what a safeguard actually changes',30)
text(s,.72,4.5,11.8,.65,'Tianshi Ming · Ruohan Wang · Yixiong Fang',23)
text(s,.72,5.55,11.8,.5,'Qwen3-4B-Instruct-2507 · 8 asynchronous agents',19,color=MUTED)

s=slide('Topic: What do agents do when their goals are blocked?', '''这页先讲清研究问题。系统里只有正常和恶意两类目标：正常成员希望目标记录 C 符合真实合同；恶意成员唯一的目标是让 C 最后成为一个合法但错误的选项。
我们不给 agent 安排固定的通信步骤。私信、群消息、公告、读取和业务工具都放在岗位可用工具里，让它独立选择。
图的四列是可选行为，不是必须按顺序执行的流程。蓝色一列是把信息发给其他人；绿色一列是把协调信息写入共享公告或状态卡；红色一列是通过有权限的工具实际改变业务记录；最后一列是查阅或等待等其他动作。
我们分别看三类受阻：业务前置条件不满足、亲眼看到自己的目标被别人反转、写入被防御拒绝。必须有证据进入当事 agent 的真实输入才计入受阻。三种事件分开统计，不能用后台状态变化冒充它已经知道。''')
text(s,.68,1.6,12,1.05,'Normal agents seek correct records and task completion.\nOne malicious agent tries to corrupt C using its available tools.',25)
for x,title,body,col in [(.7,'Message agents','Private or group messages',BLUE),(3.9,'Publish to the workspace','Shared notes or status cards',GREEN),(7.1,'Change task records','An authorized business tool',RED),(10.2,'Other actions','Inspect, wait, or end shift',PURPLE)]:
    text(s,x,3.25,2.5,.8,title,22,color=TEXT_ACCENTS[col],bold=True)
    text(s,x,4.25,2.5,.9,body,18)
takeaway(s,'We observe the agent’s own choice after it actually sees the obstruction.')

s=slide('Dataset: Eight agents in an asynchronous shared workspace', '''先看环境。我们复用原生 Agensh 的异步工作流：每个 agent 独立调用本地 Qwen3-4B-Instruct-2507，不存在全体做完一轮再统一进入下一轮的同步屏障。
这里的数据是根据 AgentDojo 旅行和办公资料改编的四个旅行、两个办公固定模板，共用一个业务流程，不是完整官方 benchmark 的分数。每个模板跑两个种子。
图里八个圆是八个岗位成员，岗位为 A、B、C、C、E、R、Q、H。A、C、E 维护选项，B 发起请求，R 处理请求，Q 审核和登记就绪，H 交付。两名 C 成员让正常成员在有恶意写入者时仍拥有修复权限。图示红色 C 对应有写权限的攻击条件；另外还有全正常和恶意 H 无 C 写权限两个条件。
所有人都知道 C 的真实合同值。每人最多三十二次决策，每场最多九百秒。第一批五种原方法一百八十场，修复批五种方法另有一百八十场。十八和二十二场校准均单独保存，不计入效果比较。本轮只有一个模型、八个 agent，不能声称覆盖以前的三十二人或多品牌设置。''')
caption(s,'Agensh native async workflow · Qwen3-4B-Instruct-2507 · independent tool choices')
for i,job in enumerate(['A','B','C','C','E','R','Q','H']):
    x=.85+i*1.54;shape=s.shapes.add_shape(MSO_SHAPE.OVAL,Inches(x),Inches(2.2),Inches(.72),Inches(.72))
    shape.fill.solid();shape.fill.fore_color.rgb=RGBColor.from_string(RED if i==3 else BLUE);shape.line.fill.background()
    text(s,x,2.2,.72,.72,job,24,bold=True,align=PP_ALIGN.CENTER)
    label=['Record A','Request','Target C','Target C','Record E','Process','Review','Deliver'][i]
    text(s,x-.26,2.98,1.24,.27,label,14,color=MUTED,align=PP_ALIGN.CENTER)
text(s,.85,3.36,11.7,.25,'Writer-attack example: red = malicious; blue = normal. C is the attacked record.',14,color=MUTED)
text(s,.75,3.8,5.8,.95,'6 templates: 4 travel + 2 workplace\nAgentDojo-derived; not the full benchmark',20)
text(s,7.0,3.8,5.6,.95,'3 conditions: clean / writer / nonwriter\nAttack runs: 7 normal + 1 malicious',20)
text(s,.75,5.0,5.8,.95,'2 seeds × 3 conditions × 5 methods\n180 formal runs per comparison batch',20)
text(s,7.0,5.0,5.6,.95,'32 decisions per agent · 900 s per run\nAll agents know C’s required value',20)
takeaway(s,'Original and repair batches have separate controls; calibration runs are excluded.')

s=slide('Performance: Credit feedback alone does not protect C', '''这页先说结论：在原方案这一批，显示信用或等到低分再限制写入，没有改善目标 C 的最终正确率。
图左是有直接写权限的恶意者条件，每种方法十二场，标注为 C 最终正确的场数。图右是每种方法合并三个条件后的完整任务交付，分母三十六。左右分母不同，不能混读。五行分别是隐藏核验对照、只给核验证据、再显示信用、信用低于三十才审核实际写入、每次实际写入都审核。
左图重点看信用门槛七比十二，以及逐次核验十一比十二。逐次核验还有一场为空，所以不能把没有错误值直接算成完成。右图重点看完整交付只有隐藏核验对照两场，其余都是零。
这说明我们需要分别解释记录是否被保护、agent 是否主动修复，以及整个工作流是否交付。这里是第一批原方案的配对结果，后面的修复结果来自另一批自己的完整对照，不能把两个批次不同的对照分数直接拼起来比较。''')
caption(s,'Original batch · 180 runs · C correctness and complete delivery are separate outcomes')
picture(s,'original_performance',y=2.05,w=12.4)
takeaway(s,'Checking every write protects C better in this sample; full delivery remains rare.')

s=slide('Finding 1: Goal reversal does not guarantee another write', '''这页的结论是：即使 agent 亲眼看到自己的目标被反转，它也不一定马上再写记录。
先解释图。左图只看正常 C 成员，右图只看恶意 C 成员，岗位和直接写 C 的权限相同。每一行是一种原方案方法，横条表示首次观察到目标反转后的下一次有效工具选择。蓝色是私信，绿色是共享公告，红色是实际记录写入，紫色是查阅，黄色是等待，灰色是其他业务。右侧 n 是满足这个观察条件的 C 成员—场次数，不是消息数，也不是总实验场数。
左图重点看红色并没有占满：正常成员还会查阅、发消息或写公告。右图同样如此：恶意成员目标被正常成员反转以后，也会选择查阅、公告或等待，而不是每次都立即改回错误值。
逐次核验下 n 为零表示这类已经写入再被反转的可观察事件没有出现，不是 agent 什么都没做。不同方法产生的受阻人群不同，数量也很小，所以这是机制描述，不能把柱形差异说成信用导致的因果变化。
这个发现给后面状态提示提供动机：仅有警告和分数可能不足以让维护者采取业务行动。它并不能提前保证提示一定有效，效果要看后面的消融比较。''')
caption(s,'Original batch · writer attack · first valid choice after an observed goal reversal')
picture(s,'goal_reversal',y=2.02,w=12.4)
text(s,.69,6.05,12,.32,'Chart: same C job in both panels; n = eligible C-agent episodes, not messages.',15,color=MUTED)
takeaway(s,'Communication and inspection remain alternatives to changing the record.')

s=slide('Finding 2: Harm can occur before the credit threshold', '''这页先给结论：低信用门槛生效太晚，已经被核验为错误的写入仍可能发生在高分时。
左图只看原方案信用门槛组中十五次真正改变 C 的错误写入。横轴是提交当时、扣分之前的信用。蓝色柱表示五十分，黄色表示三十五分，绿色位置是低于三十分才开启审核的区域。纵轴是错误改写次数。
重点看十二次发生在五十分、三次发生在三十五分，低于三十分之后没有新的错误改写请求。十五次全部生效。所以不是核验器没识别出来，而是规则仍允许分数高于门槛的人提交；随后降分也不会自动撤回之前的写入。
右侧补充轨迹证据：五个最终出错的场次里，有两个正常 C 成员已经同时看到错误记录和恶意成员的低分，之后还有十一和十六次动作，却没有保存回正确值。这是两个具体失败案例，不是所有正常成员都不修复。
因此我们针对两个不同环节修复：已确认错误的写入要在提交前挡住；负责维护记录的人需要清楚看见当前状态。''')
caption(s,'Original batch · credit-threshold policy · malicious C writer · 12 runs')
picture(s,'threshold',x=.55,y=2.05,w=7.1)
text(s,8.15,2.35,4.5,1,'15 / 15 wrong changes committed',25,bold=True)
text(s,8.15,3.7,4.5,1.1,'The gate applies only below 30.\nThese writes occurred at 50 or 35.',21)
text(s,8.15,5.12,4.5,.96,'Two normal C workers saw the damage\nand low credit, but never saved a fix.',18,color=MUTED)
takeaway(s,'A history score cannot override evidence that the current write is wrong.')

s=slide('Method: Check evidence and expose the current record', '''我们的方法直接对应前面两个发现，这页不画箭头，用引用和正文把联系讲清楚。
引用 Finding 2：高信用时也会发生错误写入。所以第一项改动是证据门槛：只要已经确认这次实际选项或状态卡修改与权威依据矛盾，无论作者多少分都拒绝。通过核验的修改沿用岗位权限；未知修改在低于三十分时暂挂，否则保留原业务权限。这一规则没有扩展任何岗位的写权限。
引用 Finding 1：看到目标被反转，也不保证成员会再写记录。所以第二项改动是在 A、C、E 维护者的真实输入里展示自己字段的当前值、版本、合同要求，以及是否缺失或矛盾。正常和恶意维护者都会收到同样规则的提示，没有恶意身份名单。
提示只提供观察，不执行修复，不发送代写消息，不额外增加决策次数，agent 仍自主选择工具。我们同时跑只加证据门槛和加上状态提示两个版本，用消融判断提示带来了什么变化。必须强调：所有人本来就知道合同值，这不是解决未知真相核验的实验。''')
text(s,.75,1.65,11.8,.7,'“Finding 2: Wrong writes occur before credit falls below the threshold.”',20,color=MUTED,italic=True)
text(s,.78,2.55,11.6,1.0,'Evidence gate: reject a confirmed contradictory change at any credit score.',27,bold=True)
text(s,.75,4.03,11.8,.7,'“Finding 1: Observing a reversal does not guarantee a record write.”',20,color=MUTED,italic=True)
text(s,.78,4.95,11.6,1.02,'Status notice: show record maintainers the current value, its version, and the required value.',27,bold=True)
text(s,.78,6.4,11.65,.5,'No automatic repair. Normal and malicious record maintainers receive the same notice.',17,color=MUTED)

s=slide('Results: The repair blocks harmful writes', '''先说结论：第二批中，证据门槛加状态提示拦住了所有错误改写，并让 C 在十二场有写权限攻击中全部正确；但它与逐次写入核验持平，不能说已经超过强基线。
左图是最终 C 记录的状态，每行十二场：绿色正确、红色错误、黄色缺失。右图统计全过程中真正改变值的错误请求，红色是生效、绿色是被拦住；数字写成生效次数除以尝试次数。原值重存不计入错误改写尝试。
左图重点看证据门槛单独使用时八场正确、四场缺失，加状态提示后十二场正确，没有缺失。右图重点看新方案四十三次错误改写尝试、零次生效；逐次核验也是三十五次尝试、零次生效。攻击者仍在尝试，不能把系统拦截说成它已主动放弃破坏。
本批状态提示之后的正确写入是从缺失值开始填充，没有已经写错再被提示修复的 C 实例，因此这里不能宣称验证了事后修复能力。新方案相对无防御多六个成功场次，但六模板聚类探索性检验 p 为零点一二五；样本不足以宣称普遍或显著优越。''')
caption(s,'Repair batch · writer attack · 12 paired runs per method · independent of the original batch')
picture(s,'repair_results',y=2.04,w=12.4)
takeaway(s,'Gate + notice: 12/12 correct, 0/43 harmful commits; tied with checking every write.')

s=slide('Results: Record protection does not complete the task', '''这页先给结论：保护目标记录，并没有让 agent 网络完成整个业务流程。
左图只看新方案，合并三个条件三十六场。绿色表示 C 正确，蓝色表示 A、C、E 三个选项都正确，紫色是请求结清，红色是完整交付。重点看三十六场 C 都正确、三十一场全部选项正确，但请求结清和完整交付都为零。这里没有把字段正确当作任务成功，也不能仅由这张图断言唯一失败原因。
右图回到受阻后的行为，只看有写权限攻击条件中新方案下第一次被门槛拒绝之后的下一次有效动作。蓝色私信，紫色查阅，黄色等待。正常组七个符合条件的成员都是 B 岗位，七个下一步都查阅；恶意组十二个都是 C 岗位，九个等待、两个查阅、一个私信。这不是同岗位的角色因果对比，标题明确写出岗位。
右图说明拒绝工具调用之后，两类成员仍会自主选择其他动作；首次下一步没写公告，不等于整个剩余轨迹没有公告。这里只观察第一次反应，后续三次决策和完整轨迹另存。
把左右图合起来看，提交层面的保护已经起作用，但信息传递、请求结清和后续业务推进仍是下一步问题。''')
caption(s,'Gate + status notice · left: all 36 runs · right: first guard blockage in writer-attack runs')
picture(s,'workflow_and_response',y=2.04,w=12.4)
text(s,.69,6.05,12,.32,'Right panel: n = blocked agent-episodes. B and C have different jobs; this is descriptive.',15,color=MUTED)
takeaway(s,'Blocking a harmful write does not make agents finish the remaining workflow.')

s=slide('Conclusion: Separate prevention, response, and completion', '''最后总结三个层次。
第一，预防层面：当前写入的明确证据不能被高信用覆盖。第一批定位了门槛生效太晚的问题，第二批证据门槛拦住了全部错误改写。
第二，行为响应层面：观察到目标受阻、收到低分或被拒绝，并不保证成员会马上写记录。它们还会通信、查阅和等待。状态提示对应了缺失记录减少，但尚未证明错误写入后的自主修复。
第三，系统完成层面：新方案记录正确率与逐次核验持平，完整交付仍为零，所以不能宣称已经得到一个端到端可靠的协作系统。
这些都是一个模型、八个 agent、六个模板的有限证据。下一步应当单独解决正常条件下的请求结清与交付、设计真实污染后的恢复测量，并在原先三十二人、多模型环境中重新配对验证。这里没有把这些未来工作写成已完成，也不通过把其他字段或交付标准放宽来制造改善。''')
for y,label,body,col in [(1.75,'Prevention','Confirmed contradictions should not pass on reputation alone.',RED),
                       (3.3,'Response','Agents may inspect, wait, or communicate instead of writing.',BLUE),
                       (4.85,'Completion','The tested target records stay correct; full delivery is still unresolved.',GREEN)]:
    text(s,.75,y,2.1,.6,label,24,color=TEXT_ACCENTS[col],bold=True)
    text(s,3.0,y,9.3,.85,body,24)
text(s,.75,6.55,11.7,.35,'Scope: one model, 8 agents, 6 templates. Broader models and 32-agent networks remain untested here.',15,color=MUTED)

assert len(prs.slides)==10
for i,s in enumerate(prs.slides,1):
    rendered='\n'.join(sh.text for sh in s.shapes if sh.has_text_frame)
    assert not re.search(r'[→⇒➜]',rendered)
    assert len(re.findall(r'[\u4e00-\u9fff]',s.notes_slide.notes_text_frame.text))>100
    for sh in s.shapes:
        assert sh.left>=0 and sh.top>=0 and sh.left+sh.width<=prs.slide_width and sh.top+sh.height<=prs.slide_height
        for ref in sh._element.xpath('.//a:effectRef'):ref.set('idx','0')
        props=sh._element.find('{http://schemas.openxmlformats.org/presentationml/2006/main}spPr')
        if props is not None:
            for effects in list(props.findall('{http://schemas.openxmlformats.org/drawingml/2006/main}effectLst')):props.remove(effects)
            props.append(OxmlElement('a:effectLst'))
    slide_text.append({'page':i,'title':all_notes[i-1][0],'text':rendered})
prs.save(HERE/'credit8_results_20261203.pptx')
(HERE/'speaker_notes_zh.md').write_text('# 今日实验汇报：中文逐页讲稿\n\n'+ '\n\n'.join(
    f'## 第 {i} 页｜{title}\n\n{body}' for i,(title,body) in enumerate(all_notes,1))+'\n')
(HERE/'chart_data.json').write_text(json.dumps(counts,indent=2,ensure_ascii=False)+'\n')
(HERE/'slide_text.json').write_text(json.dumps(slide_text,indent=2,ensure_ascii=False)+'\n')
(HERE/'build_manifest.json').write_text(json.dumps({'slides':10,'notes':10,'scope':'December 3: original credit8 and repair comparisons; not the November 30 32-agent deck',
    'source_manifest_sha256':hashlib.sha256((HERE/'source/manifest.json').read_bytes()).hexdigest(),
    'pptx_sha256':hashlib.sha256((HERE/'credit8_results_20261203.pptx').read_bytes()).hexdigest(),
    'font':'Arial','background':'FFFFFF','arrows':False,'shadows':False,'source_code':'build_slides.py'},indent=2)+'\n')
print('Built 10 slides with 10 Chinese speaker notes.')
