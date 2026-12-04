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
