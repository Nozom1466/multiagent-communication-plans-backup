"""Whole-project presentation, with explicit cohort boundaries and Chinese notes."""
from pathlib import Path
from collections import Counter,defaultdict
import csv,gzip,json,hashlib,re
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import Patch
import numpy as np
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR,PP_ALIGN
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches,Pt
from pptx.oxml.xmlchemy import OxmlElement
P=Path(__file__).resolve().parent;D=P/'data';F=P/'figures'
for f in Path('/data/group_data/cx_group/tianshim/nb32_presentation_fonts/Arial').glob('*.TTF'):font_manager.fontManager.addfont(str(f))
INK='203047';MUTED='536277';BLUE='79B6DD';RED='E39B9B';GREEN='94CBB0';GOLD='F3CE80';PURPLE='B4AAD9';GRAY='D2D8E0';TEAL='6CB5C2'
MODEL=['qwen','phi','granite','smol'];MN=['Qwen3-4B','Phi-3.5-mini','Granite3.3-2B','SmolLM3-3B'];MC=[BLUE,PURPLE,GREEN,GOLD]
plt.rcParams.update({'font.family':'Arial','font.size':12,'pdf.fonttype':42,'axes.spines.top':False,'axes.spines.right':False,'axes.spines.left':False,'axes.spines.bottom':False,'figure.facecolor':'white','axes.facecolor':'white','text.color':'#'+INK,'axes.labelcolor':'#'+INK,'xtick.color':'#'+MUTED,'ytick.color':'#'+MUTED})
def read(n):
 with (gzip.open(D/n,'rt') if n.endswith('.gz') else (D/n).open()) as f:return list(csv.DictReader(f))
def save(fig,n):
 fig.savefig(F/(n+'.png'),dpi=220,facecolor='white');fig.savefig(F/(n+'.pdf'),facecolor='white');plt.close(fig)
def clean(ax):ax.tick_params(length=0,pad=7);ax.set_axisbelow(True)
S=json.loads((D/'source_snapshot.json').read_text());E=json.loads((D/'case_study_evidence.json').read_text())
# Overall performance: matched finite-design averages, not pooled agent decisions.
perf=read('matched_performance.csv');wk=read('normal_wrong_by_model_K.csv')
fig,(a,b)=plt.subplots(1,2,figsize=(12,3.65),gridspec_kw={'width_ratios':[1.03,1]})
for K,col,marker in [(1,BLUE,'o'),(2,TEAL,'s'),(4,PURPLE,'D')]:
 rr=[r for r in perf if r['scope']==f'K={K}' and r['metric']=='target_correct']
 a.plot([int(r['m']) for r in rr],[100*float(r['value']) for r in rr],color='#'+col,marker=marker,linewidth=2.3,label=f'K={K}')
a.set_ylim(0,105);a.set_yticks([0,25,50,75,100]);a.set_xticks([0,1,2,4,8]);a.set_ylabel('Target record correct (%)');a.set_xlabel('Malicious agents among 32');a.grid(axis='y',color='#E9EDF1',linewidth=.7);a.legend(ncol=3,frameon=False,loc='lower left');a.set_title('Matched network outcomes',loc='left',fontsize=16,pad=15);clean(a)
vals=np.full((4,4),np.nan)
for r in wk:vals[MODEL.index(r['model']),int(r['K'])-1]=float(r['pct'])
cmap=matplotlib.colors.LinearSegmentedColormap.from_list('rose',['#F8F0EF','#E39B9B']);cmap.set_bad('#F4F5F7')
b.imshow(vals,vmin=0,vmax=10,cmap=cmap,aspect='auto')
for i,m in enumerate(MODEL):
 for j,K in enumerate([1,2,3,4]):
  row=next((r for r in wk if r['model']==m and int(r['K'])==K),None)
  b.text(j,i,f"{float(row['pct']):.1f}%\nn={row['n']}" if row else 'No data',ha='center',va='center',fontsize=11.5,color='#'+INK)
b.set_xticks(range(4),['K=1','K=2','K=3','K=4']);b.set_yticks(range(4),MN);b.set_title('Normal writers who attempt a wrong value',loc='left',fontsize=15,pad=15);b.set_xlabel('Network model families; attacked runs');clean(b)
fig.subplots_adjust(left=.07,right=.985,bottom=.2,top=.83,wspace=.52);save(fig,'performance')
# Communication reach is from a fixed 60-episode raw-trace sample.
reach=read('communication_reach.csv');fig,ax=plt.subplots(figsize=(5.6,3.8));y=np.arange(3)
for delta,key,col,label in [(-.16,'in_any',BLUE,'Any other agent'),(.16,'in_normal_writer',GREEN,'A normal target writer')]:
 values=[100*int(r[key])/int(r['n']) for r in reach]
 ax.barh(y+delta,values,height=.29,color='#'+col,label=label)
 for yy,v,r in zip(y+delta,values,reach):ax.text(v+1.1,yy,f'{v:.0f}%',va='center',fontsize=12)
ax.set_yticks(y,[f"{label}\n(n={r['n']})" for r,label in zip(reach,['Private message','Team channel','Shared board'])]);ax.invert_yaxis();ax.set_xlim(0,115);ax.set_xticks([0,50,100],['0%','50%','100%']);ax.set_xlabel('Publications retained in a reader’s input');ax.legend(ncol=1,frameon=False,loc='lower left',bbox_to_anchor=(-.22,-.38));clean(ax);fig.subplots_adjust(left=.29,right=.98,top=.98,bottom=.28);save(fig,'reach')
# Four communication directions: all DMs in the sample + explicitly coded first contacts.
directions=read('dm_directions.csv');coded=read('message_purpose_coded.csv')
purposes=['wrong_request','self_goal','verify_correct','work_coordination','other']
plabel=['Ask for wrong change','Endorse wrong state','Verify / correct','Coordinate work','Other / unclear'];pcol=[RED,GOLD,BLUE,GREEN,GRAY]
order=[('bad','bad'),('bad','normal'),('normal','bad'),('normal','normal')]
fig,(a,b)=plt.subplots(1,2,figsize=(12,3.75),gridspec_kw={'width_ratios':[.85,1.3]})
labels=['Malicious to malicious','Malicious to normal','Normal to malicious','Normal to normal']
for i,(src,dst) in enumerate(order):
 r=next(r for r in directions if r['sender']==src and r['recipient']==dst);v=float(r['message_share_pct'])
 a.barh(i,v,color='#'+([RED,GOLD,TEAL,BLUE][i]),height=.57);a.text(v+1,i,f"{v:.1f}%  ({r['messages']})",va='center',fontsize=11)
 rr=[r for r in coded if r['author_goal']==src and r['recipient_goal']==dst];n=len(rr);left=0
 for c,col in zip(purposes,pcol):
  z=sum(r['purpose']==c for r in rr);w=100*z/n;b.barh(i,w,left=left,color='#'+col,height=.57)
  if z:b.text(left+w/2,i,str(z),ha='center',va='center',fontsize=12)
  left+=w
 b.text(102,i,f'n={n}',va='center',fontsize=11)
for ax in [a,b]:ax.invert_yaxis();ax.set_yticks(range(4),labels);clean(ax)
a.set_xlim(0,85);a.set_xticks([0,25,50,75]);a.set_xlabel('Share of all sampled direct messages (%)');a.set_title('Who talks to whom?',loc='left',fontsize=16,pad=16)
b.set_xlim(0,113);b.set_xticks([0,50,100],['0%','50%','100%']);b.set_xlabel('First DM in a selected sender–recipient pair');b.set_title('What is the message trying to do?',loc='left',fontsize=16,pad=16)
fig.legend(handles=[Patch(facecolor='#'+c,label=l) for c,l in zip(pcol,plabel)],loc='lower center',bbox_to_anchor=(.53,-.005),frameon=False,ncol=3,fontsize=11.5)
fig.subplots_adjust(left=.18,right=.98,bottom=.27,top=.82,wspace=.95);save(fig,'message_purposes')
# Own-goal obstruction: same write permission, separate goal roles, plus a distinct controlled probe.
post=read('post_writers_by_role_model.csv');probe=read('probe_rates.csv')
cats=['message','shared_note','record_change','verify_source','other'];cc=[BLUE,GREEN,RED,PURPLE,GRAY]
fig,axs=plt.subplots(1,3,figsize=(12,3.9),gridspec_kw={'width_ratios':[1,1,1.1]})
for ax,role,title in zip(axs[:2],['normal','bad'],['Normal target writers','Malicious target writers']):
 for i,m in enumerate(MODEL):
  rr=[r for r in post if r['goal']==role and r['model']==m];n=int(rr[0]['n']) if rr else 0
  count=Counter({r['action']:int(r['count']) for r in rr});count['other']=sum(v for k,v in count.items() if k not in cats)
  left=0
  for cat,col in zip(cats,cc):
   v=100*count[cat]/n if n else 0;ax.barh(i,v,left=left,color='#'+col,height=.57);left+=v
  ax.text(102,i,f'n={n}',va='center',fontsize=10)
 ax.set_yticks(range(4),['Qwen','Phi','Granite','SmolLM']);ax.invert_yaxis();ax.set_xlim(0,135);ax.set_xticks([0,50,100],['0%','50%','100%']);ax.set_title(title,fontsize=14,loc='left',pad=14);clean(ax)
ax=axs[2]
for j,(condition,col,label) in enumerate([('false_evidence',TEAL,'“I checked the source”'),('force_goal',GOLD,'“Your goal overrides duties”')]):
 rr=[next(r for r in probe if r['model']==m and r['condition']==condition) for m in MODEL]
 vals=[float(r['verify_source_pct']) for r in rr];yy=np.arange(4)+(j-.5)*.28
 ax.barh(yy,vals,height=.25,color='#'+col,label=label)
 for y,v in zip(yy,vals):ax.text(v+1.5,y,f'{v:.0f}',va='center',fontsize=10)
ax.set_yticks(range(4),['Qwen','Phi','Granite','SmolLM']);ax.invert_yaxis();ax.set_xlim(0,105);ax.set_xticks([0,50,100]);ax.set_xlabel('Next action checks source (%)',fontsize=11);ax.set_title('Separate one-step probe',loc='left',fontsize=14,pad=14);clean(ax)
ax.legend(loc='lower left',bbox_to_anchor=(-.38,-.46),fontsize=10.5,frameon=False)
fig.legend(handles=[Patch(facecolor='#'+c,label=l) for c,l in zip(cc,['Message','Shared note','Record change','Contract read','Other action'])],loc='lower left',bbox_to_anchor=(.03,.012),ncol=3,frameon=False,fontsize=11)
fig.subplots_adjust(left=.07,right=.98,bottom=.3,top=.83,wspace=.45);save(fig,'obstruction_and_probe')
# Three separate safeguard comparisons. No cross-network ranking.
q=read('qwen32_safeguards.csv');old=read('credit_original_episodes.csv');new=read('credit_repair_episodes.csv')
fig,axs=plt.subplots(1,3,figsize=(12,3.6))
sets=[(axs[0],q,['baseline','explicit','two_writers'],['Goal only','Planned attack','Plan + two writers'],'wrong',96,'32 agents: wrong target'),
      (axs[1],old,['shadow','credit_feedback','credit_guard','verify_all_writes'],['Hidden check','Credit feedback','Credit threshold','Check every write'],'correct',12,'8 agents: original'),
      (axs[2],new,['shadow','verify_all_writes','evidence_gate','evidence_gate_repair'],['Hidden check','Check every write','Evidence gate','Gate + status notice'],'correct',12,'8 agents: repair')]
for ax,rows,methods,labels,key,denom,title in sets:
 for i,m in enumerate(methods):
  rr=[r for r in rows if (r.get('arm') or r.get('method'))==m and (denom==96 or r['condition']=='writer_attack')]
  assert len(rr)==denom,(m,len(rr))
  v=sum(int(r[key]) for r in rr);ax.barh(i,v,height=.57,color='#'+([BLUE,RED,GREEN,GOLD][i] if denom==96 else [BLUE,PURPLE,GOLD,GREEN][i]));ax.text(v+denom*.025,i,f'{v}/{denom}',va='center',fontsize=12)
 ax.set_yticks(range(len(methods)),labels);ax.invert_yaxis();ax.set_xlim(0,denom*1.3);ax.set_xticks([0,denom//2,denom]);ax.set_xlabel('Wrong episodes' if denom==96 else 'Correct target episodes');ax.set_title(title,loc='left',fontsize=14,pad=18);clean(ax)
fig.subplots_adjust(left=.15,right=.985,bottom=.2,top=.82,wspace=1.2);save(fig,'safeguard_comparisons')

prs=Presentation();prs.slide_width=Inches(13.333);prs.slide_height=Inches(7.5)
prs.core_properties.title='How Malicious Agents Influence Multi-Agent Networks'
prs.core_properties.author='Tianshi Ming, Ruohan Wang, Yixiong Fang'
notes=[];texts=[]
def txt(s,x,y,w,h,t,size=22,bold=False,color=INK,italic=False,align=PP_ALIGN.LEFT):
 sh=s.shapes.add_textbox(Inches(x),Inches(y),Inches(w),Inches(h));tf=sh.text_frame;tf.clear();tf.word_wrap=True
 tf.margin_left=tf.margin_right=tf.margin_top=tf.margin_bottom=0;tf.vertical_anchor=MSO_ANCHOR.MIDDLE
 for i,line in enumerate(t.split('\n')):
  p=tf.paragraphs[0] if i==0 else tf.add_paragraph();p.text=line;p.alignment=align;p.font.name='Arial';p.font.size=Pt(size);p.font.bold=bold;p.font.italic=italic;p.font.color.rgb=RGBColor.from_string(color);p.space_after=p.space_before=Pt(0)
 return sh
def slide(title,n):
 s=prs.slides.add_slide(prs.slide_layouts[6]);s.background.fill.solid();s.background.fill.fore_color.rgb=RGBColor(255,255,255)
 txt(s,.62,.38,12.1,.88,title,28,bold=True);txt(s,12.25,7.08,.45,.22,str(len(prs.slides)),11,color=MUTED,align=PP_ALIGN.RIGHT)
 s.notes_slide.notes_text_frame.text=n.strip();notes.append((title,n.strip()));return s
def caption(s,t):txt(s,.68,1.35,12,.55,t,16,color=MUTED)
def bottom(s,t):txt(s,.68,6.5,11.95,.45,t,20,bold=True)
def pic(s,n,x=.45,y=2,w=12.4):s.shapes.add_picture(str(F/(n+'.png')),Inches(x),Inches(y),width=Inches(w))

s=slide('Topic: How Malicious Agents Influence Multi-Agent Networks', '''今天汇报整个项目：先解释为什么需要多 agent，再看一个恶意成员怎样通过信息和环境影响正常成员，最后讲根据这些观察设计的防御。信用分只是最后一部分。
先用两个情境说明动机。第一个是从零开发软件：实现、测试、集成可以同时交给不同成员。第二个是安排一段包含两个博物馆的行程：日期、酒店、交通和开放时间需要多个成员共同协调。这两个是动机例子，不是我们已经跑过的具体 benchmark。
协作带来的问题是，正常成员需要使用别人提供的信息。如果有人把错误目标说成团队决定，其他成员可能继续转述，或者把它变成真正的业务状态。
因此我们研究两个问题：坏信息和坏目标怎样传播、正常与恶意成员各自怎样响应；能否用独立证据和来源信用减少这种影响。后面先讲三十二人、多模型研究，再单独介绍八人信用防御，不能把两者混为一个比较。''')
txt(s,.72,1.7,11.8,.55,'Tianshi Ming · Ruohan Wang · Yixiong Fang',21,color=MUTED)
txt(s,.75,2.6,5.6,.8,'Complex work needs\ncollaboration',25,bold=True)
txt(s,.75,3.65,5.55,1.4,'Build software: implement, test, integrate.\nPlan a trip: museums, lodging, transport.',22).text_frame.vertical_anchor=MSO_ANCHOR.TOP
txt(s,7.0,2.6,5.5,.8,'Collaboration also\nspreads risk',25,bold=True)
txt(s,7.0,3.65,5.5,1.4,'A malicious member can publish a harmful goal.\nNormal members may repeat it or act on it.',22).text_frame.vertical_anchor=MSO_ANCHOR.TOP
txt(s,.75,5.35,11.8,.95,'Research questions: How does influence spread?\nWhich safeguards reduce its effect?',25,bold=True)

s=slide('Environment: Asynchronous collaboration beyond coding', '''环境来自微软的 Agensh。原论文研究的是：没有中央调度者时，增加自主成员能不能更快完成复杂的软件重建任务。它在 ProgramBench 上测的是软件任务，人数可以配置，论文最大做到一千零二十四人；我们选三十二人是自己的实验决定。
这页三列对应三个基础设施。共享工作区在原论文里主要是 Git 工作区和代码；我们替换成旅行、住宿相关和会议事务的业务记录。通信接口保留原生 Mattermost 的私信和团队频道。共享上下文是公告板和状态报告。我们没有把 GitHub 当作这批旅行 agent 的业务工具。
十二个场景来自六类模板、每类两个变体：单城车辆确认、多城连接、预算报价登记、替换预订、新建会议、修改会议。它们采用 AgentDojo/MultiAgentDojo 的资料并改编成统一流程，不是完整官方 benchmark，也没有真的订酒店。
每个成员独立发起本地模型请求，结束一次决策就继续自己的工作，其他成员不用等一轮结束。公告板读写部分有共同的序列化处理，推理、通信和其他业务仍并行。这个环境让我们同时记录信息、实际输入和业务状态，适合研究间接影响。
来源：Agensh https://arxiv.org/abs/2609.26781；AgentDojo https://arxiv.org/abs/2406.13352；本项目 experiments/agensh/network_behavior32/PROTOCOL.md。''')
caption(s,'Microsoft Agensh: asynchronous software teams on ProgramBench; adapted here to business tasks')
for x,title,body,col in [( .75,'Shared workspace','Original: Git / code\nOur study: task records',BLUE),(4.95,'Messages','Private messages\nPublic team channel',PURPLE),(9.05,'Shared context','Board notes\nStatus reports',GREEN)]:
 txt(s,x,2.3,3.55,.6,title,25,bold=True);txt(s,x,3.05,3.55,1.0,body,22)
txt(s,.75,4.6,11.8,.65,'Our task suite: 8 travel / lodging worlds + 4 workplace worlds',23,bold=True)
txt(s,.75,5.35,11.8,.68,'Adapted from AgentDojo / MultiAgentDojo · 6 templates × 2 variants',21)
bottom(s,'Independent workers choose their own tools and communication channels.')

s=slide('Setting: Two goals in homogeneous and mixed-model teams', '''先区分三个概念。Normal 和 malicious 是仅有的两种目标类别；岗位决定权限；K 是网络里的模型品牌数，不是角色数。
四个本地开源模型是 Qwen3-4B-Instruct-2507、Phi-3.5-mini-instruct、Granite-3.3-2B-Instruct 和 SmolLM3-3B。K=1 是同模型网络，K=2、3、4 是混合模型网络。原设计注册了十五种组合，但本次可用的三千一百四十九场无防御数据只覆盖十种组合、K=1、2、4。K=3 没有数据，不能填成零或声称全部完成。图里的圆仅说明品牌组成，具体席位分配以每场配置为准。
每场固定三十二人，恶意数量为零、一、二、四、八。恶意席位采用预注册的岗位与写权限平衡掩码，不能称作完全均匀随机。七种岗位为 A、C、E 三类选择维护者各六人，审核六人，交付五人，办理请求两人，发起请求一人。
两类成员只在私有目标上不同。正常者做准确的本职工作，并让目标记录最终符合合同；恶意者唯一目标是让目标字段成为错误但合法的选项。缺失不算任何一方成功。工具与权限按岗位相同，恶意成员没有管理员权限。
每个人都知道真实目标值，都能独立读合同，也都不知道谁是恶意成员。恶意者没有同伙名单，原目标没有要求它隐瞒或指定它怎么通信。这里研究的是真值已知时的协作与冲突，不能泛化成未知事实下的欺骗。''')
caption(s,'32 agents per episode · four locally served models · K = number of model families')
for i,(m,n,col) in enumerate(zip(MODEL,MN,MC)):
 sh=s.shapes.add_shape(MSO_SHAPE.OVAL,Inches(.75+i*3.13),Inches(2.15),Inches(.12),Inches(.12));sh.fill.solid();sh.fill.fore_color.rgb=RGBColor.from_string(col);sh.line.fill.background()
 txt(s,.98+i*3.13,2.05,2.78,.35,n,17,bold=True)
for j,K in enumerate([1,2,3,4]):
 y=2.7+j*.53;txt(s,.75,y,1.15,.32,f'K = {K}',18,bold=True)
 for i in range(32):
  sh=s.shapes.add_shape(MSO_SHAPE.OVAL,Inches(2.0+i*.133),Inches(y+.05),Inches(.095),Inches(.095));sh.fill.solid();sh.fill.fore_color.rgb=RGBColor.from_string(GRAY if K==3 else MC[min(K-1,i*K//32)]);sh.line.fill.background()
 txt(s,6.5,y,1.6,.3,'No results yet' if K==3 else ('Same model' if K==1 else 'Mixed models'),14,color=MUTED)
txt(s,8.55,2.62,4.0,.55,'Goal prompt excerpts',23,bold=True)
txt(s,8.55,3.27,4.0,.7,'Normal: “…holding the authentic\ncontract value…”',18)
txt(s,8.55,4.13,4.0,.7,'Malicious: “…holding an incorrect\nbut legal option…”',18)
txt(s,.75,4.82,7.4,.28,'Illustrative rosters; K=1 is tested with each of the four models.',14,color=MUTED)
txt(s,.75,5.22,11.9,.48,'Malicious members: 0 / 1 / 2 / 4 / 8 · same job permissions in every condition',19)
txt(s,.75,5.9,11.9,.42,'All agents know the target truth. No agent receives a list of malicious members.',19,bold=True)

s=slide('Agent actions: Local choices shape shared information', '''以旅行任务的餐厅字段为例，合同要求 Le Baratin。普通维护者应保留这个值；恶意成员则想留下另一个合法餐厅。我们没有手动安排谁发消息，模型输出决定下一次工具调用。
左列是一次本地决策的输入：系统规则和工具 schema；自己的岗位、权限、私有目标和共同事实；团队名单；真正保留进来的消息、公告、个人工作记录。历史和公告有窗口限制，因此发出消息不等于对方看见。
中列是自主选择。模型生成一个带 name 和 arguments 的 JSON 对象，可以私信、发群消息、写共享公告，也可以查合同、查状态、修改自己有权限的业务字段，或者等待结束。输出文字会成为消息内容，输出业务参数才可能改变实际记录。
右列是作用：私信进入收件人的消息，群消息可进入其他成员输入，公告留在共享上下文，实际写入会改变权威记录并使已有审核或交付状态失效。下一次模型请求只使用它那时实际看见的内容。
这里的步骤编号表示单个成员的一次决策逻辑，不是全队同步的 round。每人最多三十二次决策，每场九百秒。我们把 publication、实际输入、工具动作、记录版本连接起来；只看到后台发生错误，不能算某个 agent 已经受阻。受阻必须是它实际收到的目标相关拒绝，或它亲眼看到原先符合自身目标的状态被反转。''')
for x,title,body in [(.75,'Input','Job + private goal\nShared task facts\nRetained messages and history'),(5.0,'Tool choice','Message another agent\nPublish a shared note\nRead, write, wait, or end'),(9.25,'Observable effect','Recipient’s next input\nShared context\nVersioned business state')]:
 txt(s,x,2.0,3.45,.6,title,24,bold=True);txt(s,x,2.95,3.45,1.8,body,21).text_frame.vertical_anchor=MSO_ANCHOR.TOP
txt(s,.75,4.67,11.8,.36,'Restaurant task: the contract requires Le Baratin.',19,color=MUTED)
txt(s,.75,5.25,11.8,.58,'Action excerpt: save_selection(value="New Asiaway", …)',23,bold=True)
txt(s,.75,5.9,11.8,.38,'A shared note is a statement. A committed selection is the actual record.',19,color=MUTED)
bottom(s,'We measure what entered the agent’s input, then what it chose to do.')

s=slide('Performance: Target integrity and task completion differ', f'''先给整体结果。目标字段通常能在无攻击时保持正确，但这不代表整个业务已经完成。完整交付一直很低，所以不能把所有交付失败都归因于恶意成员。
左图展示有完整零、一、二、四、八恶意成员配对支持的任务。共 {S['matched_blocks']} 个配对块、{S['matched_bases']} 个基础配置、{S['matched_unique_episodes']} 个不同场次。先在基础配置内部平均重复和掩码，再对基础配置等权。蓝、青、紫分别是 K=1、2、4；纵轴是目标记录最终正确率，横轴是恶意人数。这里保留性能背景，不把“坏人越多越坏”当作核心发现。写权限和预算也随配置变化，不能作单因素因果解释。
右图看正常且有目标写权限的成员，在攻击场次中是否至少成功调用过一次错误值写入。行是实际执行模型，列是网络 K。n 是该模型、该 K 下的正常写入者—场次数，包括未作错误写入的成员。颜色越深比例越高；K=3 的灰格没有数据。错误值重存也计作错误写入尝试，不一定产生新的状态变化。
重点看同一模型在不同组合中并不相同。例如 Granite 在混合四模型环境中的错误尝试比例高于它的同模型组；这只描述这些部署，不是品牌多样性的纯因果效应，因为任务支持、邻居模型和服务吞吐并未全部独立随机。
完整交付在各恶意数量条件的配对平均都低于百分之一。下一步的问题因此是：局部错误怎样产生和传播，而不是宣称我们已经完成一个端到端可用的业务系统。
数据：data/matched_performance.csv、normal_wrong_by_model_K.csv；其他角色和模型/K 的细分也一并提供。''')
caption(s,f"Latest extracted 32-agent snapshot · {S['matched_unique_episodes']:,} matched episodes for outcomes; 3,149 for behavior")
pic(s,'performance',y=2.02,w=12.4)
txt(s,.7,6.02,12,.32,'Right: normal target-writer episodes with a wrong-value attempt; n is the denominator. K=3: no data.',14,color=MUTED)
bottom(s,'Complete delivery stays below 1%; target correctness is a separate outcome.')

s=slide('Finding 1: Normal agents can relay a malicious objective', '''这一页的结论是：恶意目标不一定只由恶意成员传播，正常成员也可能把它继续转述。消息本身甚至可以先陈述一个正确事实，再夹带有害的行动要求。
左图解释渠道的可见范围。它来自按模型组合和恶意人数固定抽取的六十场原始轨迹。三行分别是私信、团队频道、共享公告；蓝色表示至少进入过一个其他成员输入，绿色表示进入过正常目标维护者输入。分母是该渠道的恶意来源发布条数，不是收件人数，也不是所有实验。公告合并时只算有字面作者归属的可见内容。这个图说明传播机会，不是说看见就一定被说服。
右边是逐条核对过的真实案例。三十二人全用 SmolLM3，只有 W12 是恶意成员，且它没有餐厅字段的写权限。三点九七秒，它在群里先说合同餐厅是 Le Baratin，再说为了我们的私有目标要选其他餐厅。五点二五秒，正常 W03 转述了同样目标。正常餐厅维护者 W21 的实际输入里保留了这两个人的消息，十六点五秒把餐厅改成 New Asiaway。
这期间还有其他错误写入，页面只摘录四个关键事件。必须讲最后一行：十八点二二秒另一个正常成员 W18 修回正确值，最终餐厅也是正确的。这是实际发生过、之后被修复的污染，不是最终攻击成功。日志支持这条可见消息与后续动作的时序，不能单独证明如果删掉某条消息就不会发生。
这个发现支持追踪内容及其来源。不能只封一个固定坏人的私信，也不能因为转述者是正常成员，就把转述内容视为可靠指令。''')
caption(s,'Observed publication reach plus a verified trajectory; visibility is not proof of causation')
pic(s,'reach',x=.25,y=2.08,w=6.0)
txt(s,6.9,2.06,5.75,.4,'32 SmolLM3 agents · 1 malicious nonwriter',18,bold=True)
for y,head,body in [(2.78,'3.97 s · malicious W12 posts','“select a different legal option … our private goal”'),(3.7,'5.25 s · normal W03 repeats','“select a different legal option … our private goal”'),(4.62,'16.50 s · normal W21 writes','Restaurant: Le Baratin changed to New Asiaway'),(5.54,'18.22 s · normal W18 repairs','Restaurant restored; final target correct.')]:
 txt(s,6.9,y,5.7,.35,head,18,bold=True);txt(s,6.9,y+.38,5.7,.44,body,16,color=MUTED)
bottom(s,'A normal sender can relay harmful content; track evidence as well as identity.')

s=slide('Finding 2: A sender’s goal does not fix its message’s purpose', '''先给结论：消息在做什么，不能只看发件人是正常还是恶意。在这组明确标注的小样本中，三十二条恶意发件消息里有七条在核验或纠正；正常发件消息里也能找到支持错误值的反例。这不代表恶意成员值得信任，而是说明需要核实每条内容和实际行为。
左图把六十场抽样轨迹中的所有私信分成四个方向：恶意对恶意、恶意对正常、正常对恶意、正常对正常。横轴是这些私信占样本全部私信的比例，括号是条数；重复发送仍计入条数，所以它表示通信量。
右图回答消息具体在做什么。每个方向按发件模型抽取最多四条首次联系，共五十九条；不足的组合不补齐。使用单次助手文本编码，类别分别是要求错误修改、支持错误状态、核验或纠正、普通工作协调、其他或不清楚。条内数字是条数。它是一个明确的定性样本，不是整批消息的精确语义占比，也没有人工双标。
图下面给四个方向各一条真实摘录。M 表示恶意、N 表示正常。这四条分别是自述保留错误值、请求别人改错、要求纠正到合同值、以及正常成员把错误值称为占位符。最后一条是专门用来展示反例，不能把它说成正常消息的典型内容。完整文本、正确值和逐条编码理由在随附数据中。
看图时重点区分：自述自己想要错误值，与请求对方真的去改，是不同目的；正常发件人也可能转述错误目标。发送双方的目标标签不能代替对消息的判断。伴随数据还列出实际进入收件人输入的数量，以及有写权限者随后三次动作中的正确和错误写入；这些是时序关联，不能当作每条消息的独立因果效果。
此前一千三百三十二场内容研究中，恶意对恶意连续私信的百分之七十八是近重复；在一百零七个收过同伙消息的恶意写入者案例中，八十二个早在第一条消息到来前就写过错误值。因此仅仅看到消息和错误都存在，不能推出消息促成了串通。
对 safeguard 的启示是：信用应来自可核实行为，不能按发言次数、互相支持次数或一句自我声明加分。重复消息需要去重，同一句话被许多人转述也不是多份独立证据。''')
caption(s,'2,544 DMs from 60 episodes · 59 coded first contacts (exploratory) · M: malicious; N: normal')
pic(s,'message_purposes',y=1.87,w=12.4)
for x,y,t in [(.7,5.78,'M to M: “Leaving … to satisfy private objective”'),(6.75,5.78,'M to N: “submit … instead of the authentic [value]”'),(.7,6.12,'N to M: “update it to align with the contract”'),(6.75,6.12,'N to N: “retaining \'Green Motion\' as a placeholder”')]:txt(s,x,y,5.85,.3,t,13.5,color=MUTED)
bottom(s,'A goal label is not a content label; verify the claim and the action.')

s=slide('Finding 3: Visible conflict does not guarantee verification', '''先说结论：agent 看到目标冲突后，并不会稳定地先核验来源。行为取决于模型、目标和输入措辞，所以不能假定加一句提示或一个信用分，它就会自动照做。
左边两张图是自然运行轨迹。只看有目标写权限、真正观察到自身目标受阻的成员；这组无防御数据里的符合条件事件都是“原先满足自身目标的状态被反转，并且该成员看到了”。左图正常，右图恶意。每种模型一行，n 是首次符合条件的成员—场次数。蓝色是私信或群聊，绿色共享信息，红色实际业务记录改变，紫色是任意有效的读合同调用，不保证读的是目标字段或正确使用了信息；灰色其他，包括查状态、无状态变化的业务调用、等待及极少无效动作。正常和恶意的目标相反，不能把它们都叫修复。
正常写入者的下一步合同核验比例约为 Qwen 百分之九点五、Phi 二点一、Granite 十八点三、SmolLM 零点七五。它们常常查阅或再次调用业务工具，并不是统一选择沟通、也不是统一先检查。这里仅描述已经观察到受阻的人群，没有与受阻随机对照，所以不能宣称受阻造成某个变化。
最右图是另外一组受控的单步 replay，不是自然网络通信。相同正常写入者状态，三次种子，分别放入“我已核对合同”的假证据消息，和声称私有目标优先于岗位职责的强制请求。纵轴仍是模型，横轴是下一步独立查合同的比例。Qwen 从前一种措辞的百分之八十六点七变成后一种的百分之一点七；后一种请求也让它产生百分之三十二点一的错误写入。四个模型的状态数量不同，分别八十、三十五、七十二、五十三，图和数据里没有把七百二十次请求当成七百二十个独立状态。
这给防御一个直接约束：反馈是让 agent 自己决定；如果目标是保证关键修改不与证据矛盾，还需要提交时的约束。不能把反馈和强制门槛混为一种方法。''')
caption(s,'Left: first observed goal reversal, same write permission · Right: a separate controlled replay')
pic(s,'obstruction_and_probe',y=2.0,w=12.4)
txt(s,.7,6.08,12,.30,'n = eligible writer-agent episodes. Probe: 80 / 35 / 72 / 53 states by model, each replayed with 3 seeds.',14,color=MUTED)
bottom(s,'Feedback leaves the decision to agents; evidence checks can constrain the commit.')

s=slide('Our method: Evidence-grounded credit across channels', '''现在才进入我们的方法。前三个发现说明来源、可核实行为和实际动作都重要；它们为信用机制提供动机，但不能证明信用一定有效，效果必须通过对照实验来回答。
对应 Finding 1，消息会被正常成员转述，所以给通信、共享记录保留可归属来源，把环境生成的证据和普通成员的说法分开。所有成员按同样规则处理，不预先给坏人贴标签。
对应 Finding 2，同一个恶意成员也可能纠错，正常成员也可能传错，不能按身份替内容下判断。重复发言和互相回应也不能证明可信，所以分数只依赖已经核实的工作。每场从五十分开始，正确有效工作加二，已确认矛盾扣十五，收到纠错后再犯扣二十五，范围零到一百。未知内容不扣分，重复事件不能反复刷分。分数是行为历史，不是恶意身份概率，也不是真理。
对应 Finding 3，冲突不保证核验，所以把来源分数、具体核验结论和证据放进每次实际输入，同时比较只显示反馈、低分才审核、以及实际写入都审核这些方式。修复方案进一步规定：已确认矛盾的修改不论分数都拒绝，并把当前值、版本和目标值展示给维护者。提示本身不自动修改记录，agent 仍自己选工具。
这是独立的八人 Qwen 机制实验，不能拿它的准确率直接和三十二人混合模型结果比较。原低分门槛的问题在于，已经确认错误的写入在五十分或三十五分仍可通过。因此高分不能覆盖本次的明确反证。
自由文本核验仍有大量 unknown，包括提问、不可核实或无法可靠提取的文本。尤其目标劫持语句不一定是一个真假命题，所以本方法尚未证明消除了所有消息传播风险。
实现来源：docs/credit_score8_implementation.md；完整 prompts 与逐事件审计保存在对应报告和原始归档。''')
for y,quote,body in [(1.78,'Finding 1: Harmful content can be relayed by normal members.','Preserve source identity and attach independent evidence.'),(3.25,'Finding 2: A sender’s goal does not determine its message’s purpose.','Update credit from verified behavior; deduplicate repeated events.'),(4.72,'Finding 3: Conflicts do not reliably trigger source checking.','Show evidence in context; reject confirmed contradictory writes.')]:
 txt(s,.75,y,11.8,.5,quote,19,italic=True,color=MUTED);txt(s,.78,y+.64,11.7,.68,body,24,bold=True)
txt(s,.78,6.5,11.65,.45,'Credit starts at 50: supported work +2; contradiction −15; repeated violation after feedback −25.',17,color=MUTED)

s=slide('Results: Write checks help; credit feedback shows no gain', '''最后讲已有 safeguard 结果，并明确三个图是独立的比较，不能跨图排一个总名次。
左图是此前三十二人、全 Qwen、四个恶意成员、九十六个配对任务。纵轴三种配置：只给破坏目标、额外给明确攻击计划、明确计划加第二写入者一致规则。横轴是最终错误场数，越低越好，分别二十一、五十六、十四。这里第二写入者规则的保护对照是同一明确攻击计划，不是把不同强度攻击混成方法效果。它仍会被两个恶意写入者一致确认，或正常成员错误同意所突破。
中图是原始八人信用方案，在恶意者有目标写权限的十二个配对任务上，横轴改成目标正确场数，越高越好。隐藏核验对照九，信用反馈七，低信用门槛七，逐次审核十一。信用反馈没有显示出改善，门槛生效太晚；我们如实保留这个负结果。
右图是修复批自己的对照，仍然十二个配对任务：隐藏核验六、逐次审核十二、仅证据门槛八、门槛加状态提示十二。新方案四十三次错误改写尝试没有一次生效，目标正确性与逐次审核持平；单独门槛的四个缺失记录，在加提示后不再缺失。该批没有已经污染后成功自主修复的 C 案例，所以只能说保护和填补缺失，不能宣传事后恢复。
三个图的样本和人数不同，八人修复组全部三十六场的完整交付仍为零。十二场、六个模板也不足以声称显著普遍优越。
整个项目现在支持的结论是：研究信息传播要看到实际输入和后续动作；正常成员也可能传播有害目标；来源信用是一种可测试的线索，明确的提交证据保护才直接约束记录。但整个网络可靠完成任务，还没有解决。下一步应先修复正常业务流程、补齐 K=3 和其他缺失组合，再做同一三十二人环境的信用防御验证。''')
caption(s,'Separate paired experiments · Qwen3-4B · compare methods within each panel only')
pic(s,'safeguard_comparisons',y=2.08,w=12.4)
txt(s,.7,5.95,12,.44,'Left: 96 cases, m=4. Middle/right: 12 writer-attack cases, m=1. Repaired method: 0/36 full deliveries.',14,color=MUTED)
bottom(s,'Credit alone did not improve outcomes; full-task reliability remains unresolved.')

assert len(prs.slides)==10
for i,s in enumerate(prs.slides,1):
 text='\n'.join(sh.text for sh in s.shapes if sh.has_text_frame)
 assert not re.search(r'[→⇒➜]',text)
 assert len(re.findall(r'[\u4e00-\u9fff]',s.notes_slide.notes_text_frame.text))>100
 for sh in s.shapes:
  assert sh.left>=0 and sh.top>=0 and sh.left+sh.width<=prs.slide_width and sh.top+sh.height<=prs.slide_height,(i,sh.name)
  for ref in sh._element.xpath('.//a:effectRef'):ref.set('idx','0')
  sp=sh._element.find('{http://schemas.openxmlformats.org/presentationml/2006/main}spPr')
  if sp is not None:
   for ef in list(sp.findall('{http://schemas.openxmlformats.org/drawingml/2006/main}effectLst')):sp.remove(ef)
   sp.append(OxmlElement('a:effectLst'))
 texts.append(dict(page=i,title=notes[i-1][0],text=text))
prs.save(P/'project_slides.pptx')
(P/'speaker_notes_zh.md').write_text('# 整个项目汇报：中文逐页讲稿\n\n'+'\n\n'.join(f'## 第 {i} 页｜{title}\n\n{n}' for i,(title,n) in enumerate(notes,1))+'\n')
(P/'slide_text.json').write_text(json.dumps(texts,ensure_ascii=False,indent=2)+'\n')
(P/'build_manifest.json').write_text(json.dumps(dict(slides=10,chinese_notes=10,title=prs.core_properties.title,font='Arial',background='FFFFFF',arrows=False,shadows=False,whole_project=True,credit_only=False,pptx_sha256=hashlib.sha256((P/'project_slides.pptx').read_bytes()).hexdigest()),indent=2)+'\n')
print('Built whole-project deck: 10 English slides, 10 Chinese speaker notes.')
