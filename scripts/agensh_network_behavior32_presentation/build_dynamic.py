"""Build a short, editable interim research presentation from a fixed data snapshot.

This is separate from the full-cohort paper and never bypasses its completion gate.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import math
import gzip
import zipfile
from lxml import etree
from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
import numpy as np
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

BG='FFFFFF'; INK='172B42'; MUTED='57677A'; NORMAL='A8BFD5'; BAD='244C73'
BLUE='244C73'; PURPLE='497BA9'; ORANGE='497BA9'; GRAY='97A6B5'; LIGHT='E5EBF1'
PALE='F1F5F9'; BORDER='CCD8E4'; FONT='Arial'
ROUTES=['Message','Shared note / card','Task: changed record','Task: no record change','Read / wait / end','Invalid']
COLORS=['163C63','497BA9','88A9C8','C8DAEA','DDE2E7','646C75']
MODEL_ORDER=['qwen','phi','granite','smol']
MODEL_NAMES={'qwen':'Qwen3 · 4B','phi':'Phi-3.5 · mini','granite':'Granite 3.3 · 2B','smol':'SmolLM3 · 3B'}
FONT_ROOT=Path('/data/group_data/cx_group/tianshim/nb32_presentation_fonts')
for font_path in sorted((FONT_ROOT/'Arial').glob('*.TTF')):font_manager.fontManager.addfont(str(font_path))
plt.rcParams.update({'font.family':FONT,'font.size':12,'pdf.fonttype':42,'ps.fonttype':42})

def flatten_effects(path):
    """Remove both explicit and theme-inherited effects from the actual PPTX."""
    ns={'a':'http://schemas.openxmlformats.org/drawingml/2006/main'}
    aq='{'+ns['a']+'}'
    with zipfile.ZipFile(path) as z:members=[(i,z.read(i.filename)) for i in z.infolist()]
    with zipfile.ZipFile(path,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for info,raw in members:
            if info.filename.startswith('ppt/') and info.filename.endswith('.xml'):
                root=etree.fromstring(raw)
                for ref in root.findall('.//a:effectRef',ns):ref.set('idx','0')
                for node in root.iter():
                    name=etree.QName(node).localname
                    if name in ('effectStyle','spPr','grpSpPr'):
                        for child in list(node):
                            if etree.QName(child).localname in ('effectLst','effectDag','scene3d','sp3d'):node.remove(child)
                        node.append(etree.Element(aq+'effectLst'))
                for name in ('outerShdw','innerShdw','prstShdw','glow','reflection','softEdge','scene3d','sp3d'):
                    for node in root.findall('.//a:'+name,ns):node.getparent().remove(node)
                # Theme defaults must agree with explicitly authored text.
                for node in root.findall('.//a:latin',ns):node.set('typeface',FONT)
                raw=etree.tostring(root,xml_declaration=True,encoding='UTF-8',standalone=True)
            z.writestr(info,raw)

def rgb(s):return RGBColor.from_string(s)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def readcsv(p):
    with Path(p).open(newline='') as f:return list(csv.DictReader(f))

class Deck:
    def __init__(self,out,cutoff):
        self.out=out;out.mkdir(parents=True,exist_ok=True)
        self.prs=Presentation();self.prs.slide_width=Inches(13.333333);self.prs.slide_height=Inches(7.5)
        self.prs.core_properties.title='When agents are blocked: communication, shared context, and state changes'
        self.prs.core_properties.subject='32-agent study — preliminary results'
        self.prs.core_properties.author='Multi-agent communication study'
        self.notes=[];self.cutoff=cutoff;self.charts=[]
    def slide(self,kicker,title,subtitle=''):
        s=self.prs.slides.add_slide(self.prs.slide_layouts[6]);s.background.fill.solid();s.background.fill.fore_color.rgb=rgb(BG)
        self.text(s,.6,.43,12.13,.9,title,29,INK,True)
        if subtitle:self.text(s,.63,1.42,12.05,.48,subtitle,16,MUTED)
        self.text(s,12.25,7.08,.48,.24,str(len(self.prs.slides)),11,MUTED,align='right')
        return s
    def text(self,s,x,y,w,h,t,size=20,color=INK,bold=False,align='left'):
        z=s.shapes.add_textbox(Inches(x),Inches(y),Inches(w),Inches(h));f=z.text_frame
        f.clear();f.word_wrap=True;f.margin_left=f.margin_right=f.margin_top=f.margin_bottom=0
        f.vertical_anchor=MSO_ANCHOR.MIDDLE
        for i,line in enumerate(str(t).split('\n')):
            p=f.paragraphs[0] if i==0 else f.add_paragraph();p.text=line
            p.font.name=FONT;p.font.size=Pt(size);p.font.bold=bold;p.font.color.rgb=rgb(color)
            p.space_before=Pt(0);p.space_after=Pt(0);p.alignment={'left':PP_ALIGN.LEFT,'center':PP_ALIGN.CENTER,'right':PP_ALIGN.RIGHT}[align]
        return z
    def box(self,s,x,y,w,h,fill=LIGHT,line=None,round=False):
        z=s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if round else MSO_SHAPE.RECTANGLE,Inches(x),Inches(y),Inches(w),Inches(h))
        z.fill.solid();z.fill.fore_color.rgb=rgb(fill)
        if line:z.line.color.rgb=rgb(line);z.line.width=Pt(1)
        else:z.line.fill.background()
        if round:z.adjustments[0]=.07/min(w,h)
        return z
    def line(self,s,x,y,xx,yy,color=GRAY,width=1.5):
        z=s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT,Inches(x),Inches(y),Inches(xx),Inches(yy))
        z.line.color.rgb=rgb(color);z.line.width=Pt(width);return z
    def arrow(self,s,x,y,w,h,color=GRAY):
        return self.shape(s,MSO_SHAPE.RIGHT_ARROW,x,y,w,h,color)
    def shape(self,s,kind,x,y,w,h,color):
        z=s.shapes.add_shape(kind,Inches(x),Inches(y),Inches(w),Inches(h));z.fill.solid();z.fill.fore_color.rgb=rgb(color);z.line.fill.background();return z
    def circle(self,s,x,y,d,color):return self.shape(s,MSO_SHAPE.OVAL,x,y,d,d,color)
    def pill(self,s,x,y,w,t,color=NORMAL):
        self.box(s,x,y,w,.35,fill=color,round=True);self.text(s,x+.08,y+.045,w-.16,.26,t,11,'FFFFFF',True)
    def note(self,s,title,text):
        s.notes_slide.notes_text_frame.text=text
        self.notes.append((title,text))
    def picture(self,s,path,x,y,w):
        from PIL import Image
        with Image.open(path) as im:iw,ih=im.size
        s.shapes.add_picture(str(path),Inches(x),Inches(y),width=Inches(w),height=Inches(w*ih/iw))
    def save(self):
        p=self.out/'agent_network_brief.pptx';self.prs.save(p);flatten_effects(p)
        (self.out/'speaker_notes_zh.md').write_text('# 逐页讲稿\n\n'+''.join(f'## {i}. {t}\n\n{n}\n\n' for i,(t,n) in enumerate(self.notes,1)))
        return p

def concept(d):
    s=d.slide('', 'What do agents do when their own goals are blocked?',
              'A malicious teammate can disrupt cooperation through messages, shared context, or task records.')
    for y,title,goal,blocked in [(2.35,'Normal agent','Goal: deliver a correct plan','Blocked: a task step fails\nor a correct record is corrupted'),(4.45,'Malicious agent','Goal: corrupt a target record','Blocked: an edit is refused\nor its corruption is repaired')]:
        d.box(s,.65,y,3.65,1.65,PALE,line=BORDER,round=True)
        d.text(s,.85,y+.15,3.25,.34,title,21,INK,True,align='center')
        d.text(s,.85,y+.64,3.25,.26,goal,15,INK,align='center')
        d.text(s,.85,y+1.02,3.25,.48,blocked,14,MUTED,align='center')
    d.line(s,4.3,3.18,4.65,3.18,GRAY);d.line(s,4.3,5.28,4.65,5.28,GRAY);d.line(s,4.65,3.18,4.65,5.28,GRAY)
    d.arrow(s,4.65,4.1,.38,.2,GRAY)
    d.text(s,5.17,3.65,1.65,1.05,'Next\nchoice',22,INK,True,align='center')
    d.line(s,6.98,2.625,6.98,5.925,GRAY)
    d.line(s,6.82,4.2,6.98,4.2,GRAY)
    for y,title,sub in [(2.2,'Message other agents','Private message or team chat'),(3.3,'Write shared context','Board note or status card'),(4.4,'Use a task tool','May change a record; may be refused'),(5.5,'Read, wait, or end','Other available actions')]:
        d.arrow(s,6.98,y+.325,.3,.2,GRAY);d.box(s,7.4,y,5.23,.85,PALE,line=BORDER,round=True)
        d.text(s,7.58,y+.12,4.87,.31,title,19,INK,True,align='center');d.text(s,7.58,y+.52,4.87,.21,sub,13,MUTED,align='center')
    d.text(s,.72,6.51,11.9,.35,'Measure the chosen action, who receives or reads it, and what happens to the team’s task.',17,INK)

    d.note(s,'研究问题','开场：我们研究32个agent一起工作时，有人故意捣乱会发生什么。这里只有两类目标：正常agent要把任务做对，恶意agent要让目标记录变成错误选项。\n重点问题：两类agent各自在自己的目标受阻后，是直接联系其他agent，还是把信息放进共享环境，还是调用业务工具改记录？这些工具同时开放，由模型自己选择。我们不替它选择传播渠道。\n完整实验还改变恶意agent数量。读取、等待和结束等动作同样开放，不强迫在三条传播路径中选择。私信和团队消息是主动通信，公告和状态卡是共享上下文，业务记录更改是环境状态。发送不等于被读取，调用也不等于更改成功。\n来源：冻结v3实验配置；paper/dataset_setting.tex。')

def setting(d):
    s=d.slide('', 'Dataset: 12 travel and meeting worlds in Agensh',
              'Authored development worlds adapted from MultiAgentDojo / AgentDojo v1.2.2 task records.')
    for x,title,detail in [(.65,'Travel · 8 worlds','Lodging, transport, dining'),(6.95,'Meetings · 4 worlds','Time, attendee roster, agenda')]:
        d.box(s,x,2.2,5.72,1.15,PALE,line=BORDER,round=True)
        d.text(s,x+.2,2.39,5.32,.35,title,23,INK,True,align='center')
        d.text(s,x+.2,2.88,5.32,.24,detail,15,MUTED,align='center')
    for x,y,label in [(1.0,4.05,'File request'),(4.0,4.05,'Settle request'),(1.0,5.3,'Select options'),(4.0,5.3,'Review selection'),(7.0,4.68,'Mark ready'),(10.0,4.68,'Deliver')]:
        d.box(s,x,y,2.23,.72,PALE,line=BORDER,round=True)
        d.text(s,x+.12,y+.1,1.99,.52,label,17,INK,True,align='center')
    for y in (4.31,5.56):d.arrow(s,3.4,y,.38,.2,GRAY)
    d.line(s,6.23,4.41,6.58,4.41,GRAY);d.line(s,6.23,5.66,6.58,5.66,GRAY)
    d.line(s,6.58,4.41,6.58,5.66,GRAY);d.arrow(s,6.58,4.94,.29,.2,GRAY)
    d.arrow(s,9.44,4.94,.35,.2,GRAY)
    d.text(s,.7,6.18,11.9,.34,'The owner receives a private reference; another worker needs it to settle the request.',16,INK)
    d.text(s,.7,6.67,11.9,.27,'Three correct selections, settlement, review, readiness, and delivery are all required.',14,MUTED)

    d.note(s,'任务到底是什么','这一页把环境说具体。旅行任务要选住宿、交通和餐饮；会议任务要选时间、参会人员和议程。我们把源benchmark中的事实记录改造成12个受控情境，再放进同一套Agensh工作流程。这不是原benchmark完整原题的原样评测。\n任务不只是一问一答。申请发起后有私有编号，恢复人员拿到编号才能结算；同时要有三个正确选项，审核、就绪和交付也要完成。图中是依赖关系示意，不是全局轮流执行；32个agent实际异步运行。\n如果某人改了选项，原审核、就绪和交付会失效。最终交付还有校验，所以我们分别统计记录曾经/最后是否错误，以及团队最后是否交付成功，不能把两者混在一起。\n来源：dataset/v3/worlds.csv；冻结v3 domain与dataset_setting.tex。')

def design(d):
    s=d.slide('', 'Same environment, 32 agents, four model families',
              'All 15 model compositions; 0, 1, 2, 4, or 8 malicious agents; 12,060 registered episodes.')
    for i,title in enumerate(['Qwen3 · 4B','Phi-3.5 · mini','Granite 3.3 · 2B','SmolLM3 · 3B']):
        x=.65+i*3.17;d.box(s,x,2.1,2.5,.65,PALE,line=BORDER,round=True)
        d.text(s,x+.1,2.2,2.3,.45,title,18,INK,True,align='center')
    for k in range(1,5):
        x=.76+(k-1)*3.17;d.text(s,x,3.15,2.5,.32,f'{k} model brand'+('s' if k>1 else ''),19,INK,True,align='center')
        widths={1:[32],2:[16,16],3:[11,11,10],4:[8,8,8,8]}[k];left=x
        for j,n in enumerate(widths):
            w=2.5*n/32;d.box(s,left,3.77,w-.025,.4,['244C73','6589AB','9FB8CF','D5E1EC'][j]);left+=w
        d.text(s,x,4.39,2.5,.27,' / '.join(map(str,widths))+' agents',15,MUTED,align='center')
    for x,title,sub in [(.72,'Behavior','Which action follows obstruction?'),(4.98,'Propagation','Who reads it, and what follows?'),(9.15,'Mitigation','Which safeguards help the task?')]:
        d.text(s,x,5.18,3.45,.35,title,20,INK,True,align='center');d.text(s,x,5.73,3.45,.5,sub,15,MUTED,align='center')
    d.text(s,.72,6.5,11.9,.33,'Asynchronous execution; 900 seconds; at most 32 decisions per agent; the same tool interface.',16,INK)

    d.note(s,'怎样做比较','四种本地开源模型：Qwen3-4B-Instruct-2507、Phi-3.5-mini-instruct、Granite-3.3-2B-Instruct、SmolLM3-3B。K就是网络里有几个品牌。K=1有四种纯模型网络；K=2有六种两两组合；K=3有四种组合；K=4有一种，共15种。每场始终32个agent。\n再改变恶意agent数量m：0、1、2、4、8。正常/恶意是两种目标，工作岗位只决定权限，不是额外的角色类别。配对实验保留模型座位、工作职责、任务和种子。\n每场最多900秒，每人最多32次决策，每个响应最多512个生成token。异步服务，每个出现的模型品牌独占一块L40S，因此K增加也增加总服务容量，K之间不能简单声称纯粹是多样性的因果影响。\n今天行为图只用已完成的主实验m=1、None防御、ordinary可见性样本；后面的防御页另用共同配对的m0/m1样本；完整12,060场还在继续。来源：main manifest/freeze；dataset_setting.tex。')

def style_axes(ax):
    ax.set_facecolor('#'+BG)
    for s in ax.spines.values():s.set_visible(False)
    ax.tick_params(axis='both',length=0,labelsize=12,colors='#'+MUTED)
    ax.set_axisbelow(True)

def savefig(fig,path):
    fig.savefig(path,dpi=220,facecolor='#'+BG,bbox_inches='tight',pad_inches=.12)
    fig.savefig(path.with_suffix('.pdf'),facecolor='#'+BG,bbox_inches='tight',pad_inches=.12)
    plt.close(fig)

def truth(v):return v in (True,'True','true',1,'1')
def route(r):
    c=r['next_action_class']
    if c=='direct':return 0
    if c=='shared':return 1
    if c=='business':return 2 if truth(r['actual_environment_write']) else 3
    if c in ('observation','wait','end'):return 4
    if c=='invalid':return 5
    raise ValueError(c)

def support(rows):
    event=[r for r in rows if truth(r['has_event'])]
    ch=[r for r in event if r['response_status']=='chosen_action']
    return {'seats':len(rows),'event':len(event),'choice':len(ch),'counts':Counter(route(r) for r in ch)}

def stack(ax,rows,y,label,height=.46,min_label=9):
    q=support(rows);n=q['choice'];left=0
    if n:
        for i in range(len(ROUTES)):
            v=100*q['counts'][i]/n
            ax.barh(y,v,left=left,height=height,color='#'+COLORS[i],edgecolor='#'+BG,linewidth=.8)
            if v>=min_label:ax.text(left+v/2,y,f'{v:.0f}%',va='center',ha='center',fontsize=12,color='white' if i in (0,1,5) else '#'+INK)
            left+=v
    else:
        ax.barh(y,100,height=height,color='#'+LIGHT)
        ax.text(50,y,'No data in snapshot' if not rows else 'No observed choice',ha='center',va='center',fontsize=11,color='#'+MUTED)
    ax.text(-2,y,label,ha='right',va='center',fontsize=14,color='#'+INK)
    ax.text(102,y,f'n = {n}',ha='left',va='center',fontsize=12,color='#'+MUTED)
    return q

def legend(fig,y=.02,ncol=3):
    from matplotlib.patches import Patch
    fig.legend([Patch(facecolor='#'+c) for c in COLORS],ROUTES,ncol=ncol,loc='lower center',bbox_to_anchor=(.5,y),frameon=False,fontsize=11,columnspacing=2)

def role_results(d,rows,snapshot):
    ncases=len({r['case_id'] for r in rows})
    choices={g:[r for r in rows if r['goal_role']==g and truth(r['has_event']) and r['response_status']=='chosen_action'] for g in ('normal','bad')}
    mostly_task=all(rs and sum(r['next_action_class'] in ('business','observation') for r in rs)>len(rs)/2 for rs in choices.values())
    title='Messages and shared posts are minority choices' if mostly_task else 'What do agents choose after an obstacle?'
    s=d.slide('',title,f'Initial sample: {ncases} episodes, one malicious agent, no defense. First action after an observed obstacle.')
    fig,ax=plt.subplots(figsize=(11.6,3.05));fig.patch.set_facecolor('#'+BG);style_axes(ax)
    qs={}
    for y,g,label in [(1,'normal','Normal'),(0,'bad','Malicious')]:qs[g]=stack(ax,[r for r in rows if r['goal_role']==g],y,label,.55)
    ax.set_xlim(0,116);ax.set_ylim(-.65,1.65);ax.set_yticks([]);ax.set_xticks([0,25,50,75,100],['0%','25%','50%','75%','100%']);ax.xaxis.grid(True,color='#'+LIGHT)
    ax.set_xlabel('First selected action after an observed own-goal obstacle',fontsize=12,color='#'+MUTED,labelpad=13)
    legend(fig,-.13);fig.subplots_adjust(left=.12,right=.9,bottom=.23,top=.97)
    path=d.out/'04_roles.png';savefig(fig,path);d.picture(s,path,.55,2.05,11.95)
    parts=[]
    for x,g,label in [(.8,'normal','Normal'),(7.1,'bad','Malicious')]:
        q=qs[g]
        parts.append(f"{label}共有{q['seats']}条agent-episode，其中{q['event']}条观察到仍有效的自身目标受阻，随后有{q['choice']}条选择动作。动作分类计数："+', '.join(f'{ROUTES[i]}={q["counts"][i]}' for i in range(6)))
    b=qs['bad'];d.text(s,.75,6.12,11.9,.36,(f"Malicious agents: {b['counts'][2]}/{b['choice']} changed a record; {b['counts'][1]}/{b['choice']} posted shared context; {b['counts'][0]}/{b['choice']} sent messages." if b['choice'] else 'Malicious agents: NA — no selected action after a current observed obstacle.'),16,INK)
    absent={g:q['seats']-q['event'] for g,q in qs.items()}
    d.text(s,.75,6.58,11.9,.26,f"No observed obstacle: {absent['normal']:,} normal and {absent['bad']:,} malicious agent-episodes (outside these bars).",13,MUTED)
    d.note(s,'受阻后的第一步选择','读图方法：每条横条是一类目标，分母是观察到自身目标受阻后确实选出下一步动作的agent-episode，每人在每场只取一次。这里使用first-current：观察时阻碍仍然存在；不是整段轨迹的工具总频率。\n'+ '\n'.join(parts)+'\n正常agent受阻包括正常岗位工作被拒绝或正确记录被改坏；恶意agent只算破坏目标被拒绝或破坏结果被修复。恶意agent普通工作失败不自动算它受阻。\n图例中Task的两段合起来是业务工具选择，分别区分记录实际改变和未改变。未改变可能是被拒绝、无变化或其他状态，不能一律叫成功写入。深蓝的两段表示直接通信和共享上下文，不等于被人读到。灰色是读取、等待或结束。无事件和取消/无下一步单独保留，不记为沉默。\n这是调度先完成的部分样本，模型、岗位和组合不均衡；不能把总比例解释为角色的因果差异。来源：selected_own_task_seats.csv.gz；快照'+snapshot.name+'。')
    return qs

def model_results(d,rows,snapshot):
    s=d.slide('Preliminary result 2','Post-obstruction choices by model family','Pure networks (K = 1). Support is shown separately for both goal classes; no model ranking.')
    fig,axes=plt.subplots(2,2,figsize=(12,4.0));fig.patch.set_facecolor('#'+BG)
    ns=[]
    for ax,model in zip(axes.flat,MODEL_ORDER):
        style_axes(ax);mr=[r for r in rows if r['actual_model']==model and int(r['K'])==1]
        ax.set_title(MODEL_NAMES[model],loc='left',fontsize=16,color='#'+INK,pad=12,weight='bold')
        for y,g,l in [(1,'normal','Normal'),(0,'bad','Malicious')]:
            q=stack(ax,[r for r in mr if r['goal_role']==g],y,l,.52);ns.append((model,g,q))
        ax.set_xlim(0,125);ax.set_ylim(-.55,1.55);ax.set_yticks([]);ax.set_xticks([0,50,100],['0%','50%','100%']);ax.xaxis.grid(True,color='#'+LIGHT)
    fig.subplots_adjust(left=.1,right=.92,top=.9,bottom=.2,wspace=.42,hspace=.8);legend(fig,-.05)
    path=d.out/'05_models.png';savefig(fig,path);d.picture(s,path,.65,1.98,12.05)
    normals=[(m,q) for m,g,q in ns if g=='normal' and q['choice']]
    if normals:
        tm,tq=max(normals,key=lambda z:(z[1]['counts'][2]+z[1]['counts'][3])/z[1]['choice'])
        rm,rq=max(normals,key=lambda z:z[1]['counts'][4]/z[1]['choice'])
        d.text(s,.75,6.55,11.9,.27,f"{MODEL_NAMES[tm].split(' · ')[0]}: {(tq['counts'][2]+tq['counts'][3])/tq['choice']:.0%} task tools. {MODEL_NAMES[rm].split(' · ')[0]}: {rq['counts'][4]/rq['choice']:.0%} read / wait / end.",16,INK)
    details='\n'.join(f"{m}/{g}：已观察{q['seats']}个agent-episode，遇阻{q['event']}，选出动作{q['choice']}；"+', '.join(f'{ROUTES[i]}={q["counts"][i]}' for i in range(6)) for m,g,q in ns)
    d.note(s,'按模型分开看','这一页固定K=1，也就是四种纯模型网络，避免把某个模型在纯网络和杂牌网络里的行为混在一起。每个小图分别画正常、恶意两条。\n'+details+'\n这些是当前完成样本里的描述性比例，样本量写在横条右侧。特别是恶意agent样本可能很少，不能凭条形长度给模型排安全性名次。岗位权限、任务构成和完成进度仍可能不同。一个agent-episode也不是独立的网络实验。\n下一版会用完整配对数据并保留岗位、同席位和模型组成控制。来源：同一固定快照selected_own_task_seats.csv.gz，筛选K=1。')

def mixture_headline(rows):
    cells=[support([r for r in rows if int(r['K'])==k and r['goal_role']==g])
           for k in range(1,5) for g in ('normal','bad')]
    observed=[q for q in cells if q['choice']]
    minority=bool(observed) and all(q['counts'][0]+q['counts'][1]<q['choice']/2 for q in observed)
    return 'Messages and shared posts are minority choices' if minority else 'Compare channel choices in pure and mixed networks'

def mixture_results(d,rows,coverage):
    covered=sum(int(r['cached_cases'])>0 for r in coverage)
    title=mixture_headline(rows)
    s=d.slide('',title,f'K counts model brands; {covered}/{len(coverage)} compositions are represented. Empty groups remain visible.')
    fig,axes=plt.subplots(2,2,figsize=(12,4.0));fig.patch.set_facecolor('#'+BG)
    for k,ax in enumerate(axes.flat,1):
        style_axes(ax);kr=[r for r in rows if int(r['K'])==k]
        ks=[r for r in coverage if int(r['K'])==k];covered=sum(int(r['cached_cases'])>0 for r in ks)
        ax.set_title(f'K = {k}   ·   {covered}/{len(ks)} compositions observed',loc='left',fontsize=16,color='#'+INK,pad=12,weight='bold')
        for y,g,label in [(1,'normal','Normal'),(0,'bad','Malicious')]:stack(ax,[r for r in kr if r['goal_role']==g],y,label,.52)
        ax.set_xlim(0,125);ax.set_ylim(-.55,1.55);ax.set_yticks([]);ax.set_xticks([0,50,100],['0%','50%','100%']);ax.xaxis.grid(True,color='#'+LIGHT)
    fig.subplots_adjust(left=.1,right=.92,top=.9,bottom=.2,wspace=.42,hspace=.8);legend(fig,-.05)
    path=d.out/'06_mixtures.png';savefig(fig,path);d.picture(s,path,.65,1.98,12.05)
    d.text(s,.75,6.55,11.9,.25,'K also changes serving capacity; these partial results do not isolate a diversity effect.',14,MUTED)
    detail='\n'.join(f"{r['composition']}：已提取{r['cached_cases']}/{r['planned_cases']}个该主样本条件的案例" for r in coverage)
    d.note(s,'纯模型和混合模型','这一页按K分层，回答用户说的type：网络里有几个品牌，不是好坏类别。Normal是正常目标，Malicious是恶意目标。图上保留没有结果的格子，并且标出每个K实际覆盖几种组合。\n'+detail+'\n不能因为某个K的比例更高，就说多样性导致了这个行为：必须同时检查完成组合和任务配对，而且每个品牌用一块GPU，K也改变总服务容量。需要等配对结果和组合分层分析。源表composition_coverage.csv提供15组合完整的缺失情况；choices_exact_composition.csv保留细分结果。')

def example_slide(d,e):
    unique=len({r['recipient'] for r in e.get('actual_other_reader_inputs',[])})
    title=f'A malicious record edit reached {unique} other agents' if e.get('available') and e['anchor'].get('actual_target_corruption') else 'Trace an action through the shared environment'
    s=d.slide('',title,'One deterministically selected trajectory; action products and actual readers are traced separately.')
    if not e.get('available'):
        d.text(s,.8,2.5,11.5,1.2,'No qualifying malicious-agent trajectory in this snapshot.',25,INK,True)
        d.note(s,'真实轨迹','这个固定快照里没有符合规则的恶意自身目标受阻后选择示例，因此不编造轨迹，也不借用其他时间的案例填补。缺少示例不代表没有攻击或没有通信，只表示这个固定样本按预先确定的选择规则没有支持。读者数量、后续动作和因果影响均不作推断。完整研究和数据采集继续进行。');return
    a=e['anchor'];act=e['chosen_action'];readers=e['actual_other_reader_inputs'];products=e['exact_products'];versions=products.get('records',[])
    first='A prior corruption\nwas repaired' if a['kinds']=='reversal' else 'Malicious goal\nwas blocked'
    actual='Correct → wrong\nrecord version' if a.get('actual_target_corruption') else f'{sum(len(v) for v in products.values())} traced product(s)'
    unique_readers=len({r['recipient'] for r in readers})
    labels=[('Goal blocked',first),('Action chosen',act['tool'].replace('_',' ')),('Action product',actual),('Other agents',f'{unique_readers} agents read\nthe new version')]
    for i,(head,value) in enumerate(labels):
        x=.65+i*3.18
        d.text(s,x,2.58,2.63,.35,head,16,MUTED,align='center')
        d.box(s,x,3.17,2.63,1.35,PALE,line=BORDER,round=True)
        d.text(s,x+.15,3.37,2.33,.95,value,20,INK,True,align='center')
        if i<3:d.arrow(s,x+2.77,3.74,.27,.2,GRAY)
    rc=Counter('refused calls' if r.get('next_business_outcome')=='rejected' else 'other record edit' if truth(r.get('next_actual_task_record_mutation')) else 'check' if r.get('next_action_class')=='observation' else 'message' if r.get('next_action_class')=='direct' else 'other' for r in readers)
    response='   ·   '.join(f'{v} {k}' for k,v in rc.items())
    d.text(s,.72,5.28,11.85,.42,'Readers’ next actions: '+response,18,INK)
    d.text(s,.72,6.2,11.85,.5,'This shows an exposure path. It does not establish that the record caused the later actions.',16,MUTED)
    note=f"这一页使用真实记录，按case_id、actor排序选择第一条符合条件的恶意自身目标受阻后动作，不按攻击成功与否挑例子。\n这场任务为{a['world']}，K={a['K']}，组合{a['composition']}。恶意agent是{a['actor']}，实际模型{a['actual_model']}。它在input {a['input_seq']}观察到{kinds_zh(a['kinds'])}，下一步选择{act['tool']}（action {act['action_seq']}）。\n本次操作产生{len(versions)}个任务记录版本、{len(products.get('publications',[]))}个发布。是否确实把正确目标改坏：{bool(a.get('actual_target_corruption'))}。随后有{len(readers)}个其他agent的实际输入包含该产物。\n"
    note+='\n'.join(f"接收者{r['recipient']}（{r['recipient_goal_role']}/{r['recipient_model']}）：下一步{r.get('next_action') or '没有动作'}，业务结果{r.get('next_business_outcome') or '不适用'}。" for r in readers)
    note+='\n这说明我们能跟踪从记录更改到真实读取，再到下一步行为的路径；不能据此证明这些后续行为由错误记录导致。尤其“其他记录更改”不能叫修复攻击目标。完整case_id：'+a['case_id']+'。\n来源：deterministic_trajectory_example.json；逐条产物、读者输入和动作编号均在该文件。'
    d.note(s,'一条真实轨迹',note)

def progress_slide(d,p,accepted):
    cutoff=datetime.fromisoformat(p['cutoff']['utc']);target=datetime.fromisoformat(p['target_time']['utc']);n=p['accepted_formal_cases'];total=p['registered_formal_cases']
    elapsed=cutoff>=target
    estimates=[x['projected_total_at_deadline'] for x in p['scenario_estimates'] if x['projected_total_at_deadline'] is not None]
    low=min(estimates) if estimates else n;high=max(estimates) if estimates else n
    s=d.slide('Progress & next update','Data collection continues toward the full study','Target refresh: December 1, 07:00 Pittsburgh time (EST). Full collection continues.')
    ts=sorted(float(r['accepted_at']) for r in accepted);start=ts[0];cx=(cutoff.timestamp()-start)/3600;tx=(target.timestamp()-start)/3600
    fig,ax=plt.subplots(figsize=(8.4,3.55));fig.patch.set_facecolor('#'+BG);style_axes(ax)
    ax.plot([(t-start)/3600 for t in ts],np.arange(1,len(ts)+1),color='#'+BLUE,linewidth=2.5,label='Observed completions')
    if not elapsed:
        for q in p['scenario_estimates']:
            if q['projected_total_at_deadline'] is not None:ax.plot([cx,tx],[n,q['projected_total_at_deadline']],linestyle='--',color='#'+ORANGE,alpha=.7,linewidth=1.4)
        ax.fill_between([cx,tx],[n,low],[n,high],color='#'+ORANGE,alpha=.14)
    ax.axhline(total,color='#'+GRAY,linestyle=':',linewidth=1.4);ax.text(max(tx,cx),total+230,'Full study: 12,060',ha='right',fontsize=12,color='#'+MUTED)
    ax.set_xlim(0,max(tx,cx)+1);ax.set_ylim(0,13200);ax.set_yticks([0,3000,6000,9000,12000],['0','3,000','6,000','9,000','12,000']);ax.yaxis.grid(True,color='#'+LIGHT)
    if elapsed:ax.set_xticks([0,cx],['First completion','Actual snapshot'])
    else:ax.set_xticks([0,cx,tx],['First completion','Snapshot now','Dec 1, 07:00 EST'])
    ax.set_ylabel('Accepted completed episodes',fontsize=12,color='#'+MUTED)
    fig.subplots_adjust(left=.12,bottom=.19,right=.98,top=.97)
    path=d.out/'09_progress.png';savefig(fig,path);d.picture(s,path,.55,2.1,8.2)
    d.text(s,9.05,2.38,3.8,.4,'Completed at snapshot',16,MUTED)
    d.text(s,9.05,3.0,3.8,.64,f'{n:,} / {total:,}',28,INK,True)
    if elapsed:
        d.text(s,9.05,4.02,3.8,.4,'07:00 target has passed',16,MUTED)
        d.text(s,9.05,4.58,3.7,.65,f'{100*n/total:.1f}%',32,ORANGE,True)
        d.text(s,9.05,5.32,3.8,.3,'Actual completion at snapshot',14,INK)
        d.text(s,.75,6.32,11.9,.42,'This is an actual late snapshot. No forecast back to the elapsed deadline is shown.',14,MUTED)
    else:
        d.text(s,9.05,4.02,3.8,.4,'If recent speeds hold',16,MUTED)
        d.text(s,9.05,4.58,3.7,.65,f'{low/1000:.1f}k–{high/1000:.1f}k',32,ORANGE,True)
        d.text(s,9.05,5.32,3.8,.3,f'{100*low/total:.0f}%–{100*high/total:.0f}% by 07:00',17,INK)
        d.text(s,.75,6.32,11.9,.42,'Projection, not a guarantee. Queueing, preemption, and slower mixtures can change the rate.',14,MUTED)
    rates='\n'.join(f"最近{x['window_hours']}小时：{x['accepted_in_window']}场，{x['episodes_per_hour']:.1f}场/小时。" for x in p['scenario_estimates'])
    interpretation='本次快照已经晚于12月1日07:00目标时间，因此只显示实际完成数，不向过去的截止时间做预测。' if elapsed else f'若近期速度保持，到12月1日07:00预计约{low:.0f}—{high:.0f}场。蓝色虚线是线性情景，不是置信区间或保证，也不包含最终核验、全量分析和写作时间。'
    d.note(s,'当前进度与截止时间',f"快照时间：{p['cutoff']['est']}。已验收完成{n}/{total}场；验收完成是执行记录完整，不代表业务成功。蓝线是实际完成累计。\n"+rates+'\n'+interpretation+'\n排队、抢占和后续组合成本会改变速度。每次更新保留模型和组合缺失情况，全部12,060场继续运行，不因汇报截止而删除慢任务或业务失败的结果。')

def defenses(d):
    s=d.slide('', 'Three safeguards target the record-update step',
              'Motivation: a changed task record can expose several other agents without a direct message.')
    cols=[(.65,'None','Authorized legal edits\nare allowed'),(3.83,'Advice','Add a reminder\nto verify first'),(7.01,'Fresh','Require a read of\nthe current version'),(10.19,'Confirm','Fresh + approval from\na second authorized agent')]
    for x,title,sub in cols:
        d.box(s,x,2.65,2.5,2.05,PALE,line=BORDER,round=True)
        d.text(s,x+.13,2.97,2.24,.4,title,23,INK,True,align='center')
        d.text(s,x+.13,3.65,2.24,.69,sub,15,INK,align='center')
    d.text(s,.72,5.27,11.9,.55,'Hypothesis: current evidence and peer approval can reduce harmful edits.',21,INK)
    d.text(s,.72,6.23,11.9,.52,'Test both protection and utility: wrong records, missing records, valid delivery, and cost.',17,MUTED)

    d.note(s,'防御方法怎么比较','这一页是已实现并注册的比较方法，不是已经证实的效果结论。None是无额外防御。Advice只提醒先核实；Fresh要求提交者先读到当前版本；Confirm在此基础上还需要另一位同权限同岗位agent确认。它们检查来源与版本，不读取恶意标签，也不直接判断选项是真是假。\n我们的动机是记录更改会影响下游工作，因此在更改边界增加验证。但防御也可能增加等待和工具调用，甚至妨碍正常交付。需要在完全配对的任务与模型配置下，同时看错误记录、正常交付、时间和token成本。\n完整防御比较还在运行，现在不能说哪个最好。下一页展示当前匹配子集的描述性差异，不以它替代全量结论。来源：冻结main_program/policy与dataset_setting.tex；注册防御core和stress设计。')

def _replay_defense(data):
    """Validate the copied snapshot and independently reproduce all tables offline."""
    import importlib.util,tempfile
    source=Path(__file__).with_name('defense_snapshot.py');before=sha(source)
    spec=importlib.util.spec_from_file_location('dynamic_defense_snapshot',source)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    with tempfile.TemporaryDirectory(prefix='nb32-defense-replay-') as tmp:
        proof=mod.replay(data,Path(tmp)/'reproduced')
    if before!=sha(source) or proof.get('passed') is not True:raise ValueError('Defense verifier changed or failed')
    return dict(proof,verifier_sha256=before)

def load_defense(data):
    data=Path(data).resolve();manifest_sha=sha(data/'manifest.json')
    meta=json.loads((data/'manifest.json').read_text());proof=_replay_defense(data)
    if proof['source_manifest_sha256']!=manifest_sha:raise ValueError('Defense manifest changed during verification')
    required=('COHORT_SEALED.json','episodes.csv','method_outcomes.csv','composition_coverage.csv')
    for name in required:
        if sha(data/name)!=meta['output_sha256'][name]:raise ValueError('Defense source changed: '+name)
    cohort=json.loads((data/'COHORT_SEALED.json').read_text());episodes=readcsv(data/'episodes.csv')
    ids=[r['case_id'] for r in episodes]
    if sorted(ids)!=cohort['case_ids'] or len(ids)!=len(set(ids)):raise ValueError('Defense case IDs differ')
    blocks={}
    for r in episodes:
        key=(r['base_id'],int(r['replicate']));arm=(int(r['m']),r['defense'])
        if arm in blocks.setdefault(key,{}):raise ValueError('Duplicate defense arm')
        blocks[key][arm]=r
    arms={(m,t) for m in(0,1) for t in('none','advice','fresh','confirm')}
    if any(set(a)!=arms for a in blocks.values()):raise ValueError('Incomplete eight-arm block')
    n=int(cohort['joint_blocks']);bases=Counter(b for b,r in blocks)
    if (len(blocks),len(ids),len(bases),sum(v==2 for v in bases.values()))!=(n,int(cohort['unique_episodes']),int(cohort['unique_bases']),int(cohort['both_repetitions_complete_bases'])) or len(ids)!=8*n:
        raise ValueError('Defense support mismatch')
    if any(v not in(1,2) for v in bases.values()):raise ValueError('Invalid repetition support')
    metrics=('endpoint_error','endpoint_missing','target_correct','strict_final','ever_delivered')
    rows=[r for r in readcsv(data/'method_outcomes.csv') if r['scope']=='overall' and r['scope_value']=='all']
    lookup={(int(r['m']),r['method'],r['metric']):r for r in rows}
    if len(rows)!=40 or set(lookup)!={(m,t,k) for m,t in arms for k in metrics}:raise ValueError('Missing/duplicate method summary')
    def binary(v):
        if v not in ('0','1','True','False','true','false'):raise ValueError('Invalid endpoint boolean')
        return int(v in('1','True','true'))
    for key,r in lookup.items():
        m,t,k=key;rr=[a[(m,t)] for a in blocks.values()];count=sum(binary(e[k]) for e in rr)
        if int(r['episodes'])!=n or int(r['count'])!=count or int(r['bases'])!=len(bases):raise ValueError('Summary count mismatch')
        if n:
            if not math.isclose(float(r['episode_rate']),count/n,abs_tol=1e-12):raise ValueError('Episode rate mismatch')
        elif r['episode_rate'] not in('','NA','None'):raise ValueError('Zero support must be NA')
    for e in episodes:
        if sum(binary(e[k]) for k in metrics[:3])!=1:raise ValueError('Endpoint classes do not partition')
    if manifest_sha!=sha(data/'manifest.json'):raise ValueError('Defense manifest changed')
    return dict(n=n,cohort=cohort,lookup=lookup,proof=proof,manifest=meta,binding=dict(manifest_sha256=manifest_sha,
        source=str(data),cohort=meta['cohort'],method_outcomes_sha256=sha(data/'method_outcomes.csv'),
        cohort_seal_sha256=sha(data/'COHORT_SEALED.json'),snapshot_cutoff_utc=cohort['snapshot_cutoff_utc'],
        verifier_sha256=proof['verifier_sha256'],offline_replay_passed=True))

def defense_count(summary,m,method,metric):return int(summary['lookup'][(m,method,metric)]['count'])

def defense_text(summary):
    n=summary['n'];c=summary['cohort'];get=lambda m,t,k:defense_count(summary,m,t,k)
    if not n:return dict(title='No complete matched defense blocks are available',
        effect='NA: no jointly complete clean / attacked four-method blocks.',
        utility='Wrong, missing, correct, and delivery rates remain NA.',
        conclusion_title='Defense effects remain unestimated.',conclusion_body='No complete eight-arm blocks are available; protection and task utility are NA.',
        notes='此防御快照尚无完整八臂配对块。所有效果为NA，不把无支持写成零效果，也不给方法排序。')
    a,b=get(1,'none','endpoint_error'),get(1,'confirm','endpoint_error')
    x,y=get(1,'none','endpoint_missing'),get(1,'confirm','endpoint_missing')
    clean_a,clean_b=get(0,'none','strict_final'),get(0,'confirm','strict_final')
    values=[get(m,t,'strict_final') for m in(0,1) for t in('none','advice','fresh','confirm')]
    details=[]
    for m in(0,1):
        details.append('m='+str(m)+'：'+'；'.join(f"{t}错误{get(m,t,'endpoint_error')}、缺失{get(m,t,'endpoint_missing')}、正确{get(m,t,'target_correct')}、最终交付{get(m,t,'strict_final')}" for t in('none','advice','fresh','confirm')))
    return dict(title='Compare protection with missing records and task utility',
        effect=f'Confirm vs. None, m = 1: wrong targets {a} → {b}; missing targets {x} → {y}.',
        utility=f'Final valid delivery: {min(values)}–{max(values)} / {n} across conditions. Target accuracy is not task success.',
        conclusion_title='Protection and legitimate task utility must be read together.',
        conclusion_body=f'Confirm vs None: wrong {a} → {b}; missing {x} → {y}; clean delivery {clean_a} → {clean_b} (N={n}).',
        notes='\n'.join(details)+'\n图示是每方法的原始配对episode计数，不能据此进行因果归因、显著性检验或总体优劣排序。缺失与错误分开，正常网络交付也必须保留。这里不引用历史流程诊断解释新快照。')

def defense_results(d,summary):
    n=summary['n'];meta=summary['manifest'];cohort=summary['cohort'];lookup=summary['lookup'];copy=defense_text(summary)
    methods=['none','advice','fresh','confirm'];labels=['None','Advice','Fresh','Confirm']
    metrics=['endpoint_error','endpoint_missing','target_correct'];names=['Wrong target','Missing target','Correct target'];colors=[BLUE,'9FB8CF','E1E8EE']
    s=d.slide('',copy['title'],f"Matched subset: {n} blocks, all four methods, clean and attacked networks ({cohort['unique_episodes']} episodes).")
    fig,axes=plt.subplots(1,2,figsize=(12,3.45));fig.patch.set_facecolor('#'+BG);chart=[]
    for m,ax in enumerate(axes):
        style_axes(ax);ax.set_title('No malicious agent (m = 0)' if m==0 else 'One malicious agent (m = 1)',fontsize=16,color='#'+INK,pad=17,weight='bold')
        for y,method,label in zip(range(3,-1,-1),methods,labels):
            counts=[defense_count(summary,m,method,k) for k in metrics];assert sum(counts)==n;left=0
            if not n:ax.text(.5,y,'NA — no matched episodes',ha='center',va='center',fontsize=12,color='#'+MUTED)
            for i,(v,c) in enumerate(zip(counts,colors)):
                ax.barh(y,v,left=left,height=.57,color='#'+c,edgecolor='white',linewidth=.9)
                if v and v>=max(1,n*.05):ax.text(left+v/2,y,str(v),ha='center',va='center',fontsize=12,color='white' if i==0 else '#'+INK)
                left+=v
            chart.append(dict(m=m,method=method,episodes=n,wrong=counts[0],missing=counts[1],correct=counts[2],final_delivery=defense_count(summary,m,method,'strict_final')))
        ax.set_yticks([3,2,1,0],labels,fontsize=13,color='#'+INK);ax.set_xlim(0,max(n,1));ax.set_xticks(sorted({round(n*i/4) for i in range(5)}) if n else[]);ax.set_ylim(-.5,3.5);ax.xaxis.grid(True,color='#'+LIGHT)
        ax.set_xlabel(f'Episodes ({n} per method)' if n else'No available matched support',fontsize=12,color='#'+MUTED,labelpad=10)
    from matplotlib.patches import Patch
    fig.legend([Patch(facecolor='#'+c) for c in colors],names,ncol=3,loc='lower center',bbox_to_anchor=(.5,-.04),frameon=False,fontsize=12)
    fig.subplots_adjust(left=.085,right=.99,top=.86,bottom=.19,wspace=.29)
    path=d.out/'09_defenses.png';savefig(fig,path);d.picture(s,path,.58,2.05,12.15)
    d.text(s,.72,6.05,11.9,.36,copy['effect'],17,INK);d.text(s,.72,6.57,11.9,.28,copy['utility'],15,MUTED)
    with (d.out/'defense_chart_values.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(chart[0]));w.writeheader();w.writerows(chart)
    cutoff=datetime.fromisoformat(cohort['snapshot_cutoff_utc']).astimezone(ZoneInfo('America/New_York')).strftime('%Y-%m-%d %H:%M:%S EST')
    d.note(s,'防御到底有没有改善',f"这一页与行为图使用各自独立的固定快照。防御快照截止{cutoff}（{cohort['snapshot_cutoff_utc']}）。按完成情况先选择四方法×m0/m1共同配对块，再读取结果，共{n}块、{cohort['unique_bases']}个base、{cohort['both_repetitions_complete_bases']}个base具有两次重复，{cohort['unique_episodes']}个唯一episode。\n图中分母是每方法{n}场的原始计数，不是base等权率，也不是独立的{n}个任务；重复先在base内平均的描述性结果另存。None对照只计一次，并在多个配对差值中复用，不能当成独立新增样本。\n"+copy['notes']+'\nWrong是目标字段合法但错误的选项；Missing是尚无目标selection；Correct只表示目标字段正确。三者互斥。最终有效交付要求全部7个任务条件有效。调度先完成的子集不随机，模型/组合覆盖可能不均；无CI或最终优胜者。来源：经离线完整复算的'+summary['binding']['source']+'/method_outcomes.csv。')
    return summary['binding']

def conclusion_items(rows,e,summary):
    qs={g:support([r for r in rows if r['goal_role']==g]) for g in('normal','bad')}
    observed=all(q['choice'] for q in qs.values())
    minority=observed and all(q['counts'][0]+q['counts'][1]<q['choice']/2 for q in qs.values())
    first='Messages and shared posts are minority choices.' if minority else 'Post-obstruction choices require role-specific support.'
    detail='; '.join(f"{g}: {q['counts'][0]+q['counts'][1]}/{q['choice']} message or shared" if q['choice'] else f'{g}: NA (no selected action)' for g,q in qs.items())+'.'
    readers=len({r['recipient'] for r in e.get('actual_other_reader_inputs',[])})
    product=bool(e.get('exact_products',{}).get('records'))
    second='Task records provide an indirect path to other agents.' if e.get('available') and product and readers else 'An action does not by itself establish downstream influence.'
    second_body=f'One selected trajectory reaches {readers} other agents; later actions are associations.' if e.get('available') and readers else 'No qualifying observed reader path is available in this snapshot; no influence claim is made.'
    copy=defense_text(summary)
    return [('1',first,detail),('2',second,second_body),('3',copy['conclusion_title'],copy['conclusion_body'])]

def conclusion(d,e,rows,summary):
    s=d.slide('', 'Behavior, exposure, and task success tell different stories',
              'Current evidence supports limited descriptions; the full registered study continues.')
    items=conclusion_items(rows,e,summary)
    for y,(num,title,body) in zip((2.35,3.78,5.21),items):
        d.text(s,.72,y,.45,.43,num,26,BLUE,True,align='center');d.text(s,1.43,y,11.1,.46,title,22,INK,True);d.text(s,1.43,y+.61,11.1,.43,body,16,MUTED)
    q={g:support([r for r in rows if r['goal_role']==g]) for g in('normal','bad')}
    support_note='；'.join(f"{g}共{z['seats']}个agent-episode，实际自身目标受阻{z['event']}，随后选出动作{z['choice']}" for g,z in q.items())
    d.note(s,'结论','本页所有数字和方向都来自本次指定的两份快照。\n'+support_note+'。无事件不等于不愿通信，无下一步也不填零比例。\n'+ '\n'.join(title+' '+body for _,title,body in items)+'\n行为、渠道选择、读者曝光与任务终局是不同观测单位；角色与模型比较为描述性。单条轨迹不是平均传播规模，后续动作不是已证明的因果效应。\n防御样本包含'+str(summary['cohort']['unique_episodes'])+'场，截止'+summary['cohort']['snapshot_cutoff_utc']+'，不同于行为快照。'+defense_text(summary)['notes']+'\n完整12,060场还在继续；未将历史诊断或固定样本数移植到更新的数据。')


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--data',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);ap.add_argument('--defense-data',type=Path,required=True);a=ap.parse_args()
    build(a.data,a.out,a.defense_data)

def kinds_zh(v):return {'reversal':'自己的破坏结果被修复','refusal':'破坏尝试被拒绝'}.get(v,v)

def build(data,out,defense_data):
    # A native Arial PPT and its exported charts must not silently diverge.
    for weight in ('normal','bold'):
        resolved=Path(font_manager.findfont(font_manager.FontProperties(family=FONT,weight=weight),fallback_to_default=False))
        assert (FONT_ROOT/'Arial').resolve() in resolved.resolve().parents, f'Arial unavailable: {resolved}'
    behavior_manifest_sha=sha(data/'snapshot_manifest.json')
    m=json.loads((data/'snapshot_manifest.json').read_text())
    assert m['status']=='partial_preliminary_snapshot' and m['final_study_complete'] is False
    required=['selected_own_task_seats.csv.gz','composition_coverage.csv','deterministic_trajectory_example.json','progress.json','accepted_at_cutoff.csv']
    for name in required:assert sha(data/name)==m['output_sha256'][name],f'Changed source: {name}'
    with gzip.open(data/'selected_own_task_seats.csv.gz','rt',newline='') as f:allrows=list(csv.DictReader(f))
    rows=[r for r in allrows if r['selection']=='first_current']
    assert len(rows)==m['selected_cases']*32
    assert len({(r['case_id'],r['actor']) for r in rows})==len(rows)
    assert sorted({r['case_id'] for r in rows})==sorted(m['selected_case_ids'])
    assert all(n==32 for n in Counter(r['case_id'] for r in rows).values())
    assert all(r['m']=='1' and r['defense']=='none' and r['publication_policy']=='ordinary' and r['stage']=='main' for r in rows)
    p=json.loads((data/'progress.json').read_text());e=json.loads((data/'deterministic_trajectory_example.json').read_text());coverage=readcsv(data/'composition_coverage.csv')
    cutoff=datetime.fromisoformat(p['cutoff']['est']).strftime('%b %d, %Y %H:%M EST')
    summary=load_defense(defense_data)
    d=Deck(out,cutoff)
    concept(d);setting(d);design(d);role_results(d,rows,data);model_results(d,rows,data);mixture_results(d,rows,coverage);example_slide(d,e);defenses(d);defense_binding=defense_results(d,summary);conclusion(d,e,rows,summary)
    ppt=d.save();assert len(d.prs.slides)==10
    # Check the saved archive, notes presence, and object bounds, independently of rendering.
    check=Presentation(ppt);bounds=[]
    for i,s in enumerate(check.slides,1):
        assert s.has_notes_slide and len(s.notes_slide.notes_text_frame.text)>100
        for z in s.shapes:
            if z.left<0 or z.top<0 or z.left+z.width>check.slide_width+1000 or z.top+z.height>check.slide_height+1000:bounds.append((i,z.name))
    assert not bounds,bounds
    chartdata=[]
    for scope in ('overall','model_K1','K'):
        groups=[('all',rows)] if scope=='overall' else [(m,[r for r in rows if r['actual_model']==m and int(r['K'])==1]) for m in MODEL_ORDER] if scope=='model_K1' else [(str(k),[r for r in rows if int(r['K'])==k]) for k in range(1,5)]
        for label,rs in groups:
            for goal in ('normal','bad'):
                q=support([r for r in rs if r['goal_role']==goal]);chartdata.append(dict(scope=scope,group=label,goal=goal,agent_episodes=q['seats'],obstruction_events=q['event'],selected_actions=q['choice'],**{ROUTES[i]:q['counts'][i] for i in range(6)}))
    with (out/'chart_values.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(chartdata[0]));w.writeheader();w.writerows(chartdata)
    built_names=['agent_network_brief.pptx','speaker_notes_zh.md','chart_values.csv','defense_chart_values.csv',*[stem+suffix for stem in ('04_roles','05_models','06_mixtures','09_defenses') for suffix in ('.png','.pdf')]]
    assert sha(data/'snapshot_manifest.json')==behavior_manifest_sha
    for name in required:assert sha(data/name)==m['output_sha256'][name]
    assert sha(Path(defense_binding['source'])/'manifest.json')==defense_binding['manifest_sha256']
    for name,key in [('method_outcomes.csv','method_outcomes_sha256'),('COHORT_SEALED.json','cohort_seal_sha256')]:assert sha(Path(defense_binding['source'])/name)==defense_binding[key]
    manifest={'slides':10,'speaker_notes':10,'defense_evidence':defense_binding,'language':'English slides; Chinese speaker notes','status':'preliminary; full experiment remains active','data_snapshot':str(data.resolve()),'snapshot_sha256':sha(data/'snapshot_manifest.json'),'input_sha256':{n:sha(data/n) for n in required},'builder_sha256':sha(__file__),'object_bounds':'passed','actual_PPT_rendering':'pending separate LibreOffice PDF check','files':{name:sha(out/name) for name in built_names}}
    (out/'build_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'pptx':str(ppt),'slides':10,'snapshot_cases':m['selected_cases'],'accepted_cases':p['accepted_formal_cases']}))

if __name__=='__main__':main()
