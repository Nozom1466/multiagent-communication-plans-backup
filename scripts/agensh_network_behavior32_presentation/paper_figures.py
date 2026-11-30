"""Column-sized figures for the closed 382/1440 interim paper snapshots only.

Uses copied, source-bound CSVs; never reads live experiment results. All figures
are exactly 3.03 inches wide with text at least 9 points, without tight cropping.
"""
from __future__ import annotations
import argparse
from collections import Counter
import csv
import gzip
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import Patch

HERE=Path(__file__).resolve()
START=hashlib.sha256(HERE.read_bytes()).hexdigest()
WIDTH=3.03
FONT=Path('/data/group_data/cx_group/tianshim/nb32_presentation_fonts/Arial')
COLORS=['#163C63','#497BA9','#88A9C8','#C8DAEA','#DDE2E7','#646C75']
LABELS=['Message','Shared note/card','Task: changed','Task: no change','Read/wait/end','Invalid']
MODELS=['qwen','phi','granite','smol']
NAMES=['Qwen3 (4B)','Phi-3.5 mini','Granite 3.3 (2B)','SmolLM3 (3B)']
INK='#172B42';MUTED='#57677A'

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def load(p):return json.loads(Path(p).read_text())
def csvrows(p):
    with Path(p).open(newline='') as stream:return list(csv.DictReader(stream))
def truth(v):return v in (True,'True','true','1',1)

def summarize(rows):
    events=[r for r in rows if truth(r['has_event'])]
    chosen=[r for r in events if r['response_status']=='chosen_action']
    count=Counter()
    for r in chosen:
        action=r['next_action_class']
        if action=='direct':i=0
        elif action=='shared':i=1
        elif action=='business':i=2 if truth(r['actual_environment_write']) else 3
        elif action in ('observation','wait','end'):i=4
        elif action=='invalid':i=5
        else:raise ValueError(action)
        count[i]+=1
    assert sum(count.values())==len(chosen)
    return dict(agent_episodes=len(rows),obstruction_events=len(events),selected_actions=len(chosen),
                **{f'bin_{i}_count':count[i] for i in range(6)})

def axes_style(ax):
    for spine in ax.spines.values():spine.set_visible(False)
    ax.tick_params(length=0,labelsize=9,colors=MUTED)
    ax.set_axisbelow(True);ax.xaxis.grid(True,color='#E5EBF1',linewidth=.5)
    ax.set_yticks([]);ax.set_xticks([0,50,100],['0%','50%','100%'])
    ax.set_xlim(0,135)

def bar(ax,row,y,label):
    n=row['selected_actions'];left=0
    if n:
        for i,color in enumerate(COLORS):
            value=100*row[f'bin_{i}_count']/n
            ax.barh(y,value,left=left,height=.53,color=color,edgecolor='white',linewidth=.3)
            if value>=24:
                ax.text(left+value/2,y,f'{value:.0f}%',va='center',ha='center',fontsize=9,
                        color='white' if i in (0,1,5) else INK)
            left+=value
    else:
        ax.barh(y,100,height=.53,color='#E5EBF1')
        ax.text(50,y,'NA',ha='center',va='center',fontsize=9,color=MUTED)
    ax.text(-3,y,label,ha='right',va='center',fontsize=9,color=INK)
    ax.text(103,y,f'n={n:,}',ha='left',va='center',fontsize=9,color=MUTED)

def legend(fig):
    fig.legend([Patch(facecolor=c) for c in COLORS],LABELS,ncol=2,loc='lower center',
               bbox_to_anchor=(.5,.008),frameon=False,fontsize=9,handlelength=1.05,
               handletextpad=.4,columnspacing=1.1,labelspacing=.45)

def save(fig,out,name,rows,caption):
    fig.canvas.draw();renderer=fig.canvas.get_renderer();width,height=fig.canvas.get_width_height()
    for artist in fig.findobj(matplotlib.text.Text):
        if artist.get_visible() and artist.get_text().strip():
            assert artist.get_fontsize()>=9,(name,artist.get_text(),'small font')
            box=artist.get_window_extent(renderer)
            assert box.x0>=-1 and box.y0>=-1 and box.x1<=width+1 and box.y1<=height+1,(name,artist.get_text(),tuple(box.bounds),(width,height))
    fig.savefig(out/(name+'.pdf'),facecolor='white')
    fig.savefig(out/(name+'.png'),dpi=300,facecolor='white')
    size=fig.get_size_inches().tolist();plt.close(fig)
    path=out/(name+'.csv')
    with path.open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    return dict(name=name,width_inches=size[0],height_inches=size[1],minimum_font_points=9,
                caption=caption,outputs={ext:dict(path=name+'.'+ext,sha256=sha(out/(name+'.'+ext))) for ext in ('pdf','png','csv')})

def behavior_figures(out,rows,coverage):
    figures=[]
    values=[dict(goal_role=goal,**summarize([r for r in rows if r['goal_role']==goal])) for goal in ('normal','bad')]
    assert [r['selected_actions'] for r in values]==[4436,29]
    fig=plt.figure(figsize=(WIDTH,2.15));ax=fig.add_axes([.265,.43,.70,.43]);axes_style(ax);ax.set_ylim(-.55,1.65)
    for y,label,row in zip([1,0],['Normal','Malicious'],values):bar(ax,row,y,label)
    fig.text(.5,.94,'First current own-goal obstruction',ha='center',fontsize=9.5,color=INK)
    legend(fig)
    figures.append(save(fig,out,'interim_roles',values,
        'First selected action after the first own-goal obstruction still current when observed, in 382 m=1/None/ordinary episodes. '
        'The normal and malicious denominators are 4,436 and 29 agent-episodes. Six classes are exhaustive; task calls with no record change include refusals, staging and no-ops. This is not whole-trajectory behavior.'))
    for view in ('model','K'):
        fig=plt.figure(figsize=(WIDTH,4.15));ax=fig.add_axes([.265,.235,.70,.70]);axes_style(ax);ax.set_ylim(-.6,10.45)
        table=[]
        for j in range(4):
            if view=='model':
                group=MODELS[j];subset=[r for r in rows if r['actual_model']==group and int(r['K'])==1];heading=NAMES[j]
            else:
                group=str(j+1);subset=[r for r in rows if int(r['K'])==j+1]
                cells=[c for c in coverage if int(c['K'])==j+1]
                observed=sum(int(c['cached_cases'])>0 for c in cells)
                heading=f'K={j+1}: {observed}/{len(cells)} compositions'
            y=9.35-2.5*j
            ax.text(0,y+.47,heading,ha='left',va='bottom',fontsize=9.5,fontweight='bold',color=INK)
            for offset,goal,label in [(0,'normal','Normal'),(.77,'bad','Malicious')]:
                row=dict(group=group,goal_role=goal,**summarize([r for r in subset if r['goal_role']==goal]));table.append(row);bar(ax,row,y-offset,label)
        legend(fig)
        caption=('Pure-model (K=1) conditional action profiles. Malicious support is only 7/3/6/5 selected agent-episodes for Qwen/Phi/Granite/Smol; no safety ranking is established.' if view=='model' else
                 'Conditional action profiles by number of model brands K. K=3 has no observed episodes and remains NA, not 0% behavior. K changes both composition and serving capacity; no diversity-only causal effect is identified.')
        figures.append(save(fig,out,'interim_'+('models' if view=='model' else 'types'),table,caption+' Same first-current six-bin definition as the role figure. Denominators are selected agent-episodes, not independent networks.'))
    return figures

def defense_figure(out,data):
    rows=csvrows(data/'method_outcomes.csv');lookup={}
    for row in rows:
        if row['scope']=='overall':
            key=(int(row['m']),row['method'],row['metric']);assert key not in lookup;lookup[key]=row
    methods=['none','advice','fresh','confirm'];metrics=['endpoint_error','endpoint_missing','target_correct']
    colors=['#163C63','#97A6B5','#DDE2E7'];fig=plt.figure(figsize=(WIDTH,3.2));table=[]
    for m,bottom in [(0,.565),(1,.17)]:
        ax=fig.add_axes([.24,bottom,.725,.29]);axes_style(ax);ax.set_xlim(0,145);ax.set_ylim(-.55,3.75)
        ax.text(0,3.65,'Clean (m=0)' if m==0 else 'Attacked (m=1)',fontsize=9.5,fontweight='bold',va='bottom',color=INK)
        ax.text(123,3.65,'Delivery',fontsize=9,ha='center',va='bottom',color=INK)
        for j,method in enumerate(methods):
            source=[lookup[m,method,metric] for metric in metrics];n=int(source[0]['episodes'])
            assert n==180 and all(int(r['episodes'])==n and int(r['bases'])==122 for r in source)
            counts=[int(r['count']) for r in source];assert sum(counts)==n
            delivered=int(lookup[m,method,'strict_final']['count']);assert 0<=delivered<=n
            y=3-j;left=0
            for value,color in zip(counts,colors):
                pct=100*value/n;ax.barh(y,pct,left=left,height=.59,color=color,edgecolor='white',linewidth=.3)
                if pct>=24:ax.text(left+pct/2,y,f'{pct:.0f}%',ha='center',va='center',fontsize=9,color='white' if color==colors[0] else INK)
                left+=pct
            ax.text(-3,y,method.title(),ha='right',va='center',fontsize=9,color=INK)
            ax.text(123,y,f'{delivered}/{n}',ha='center',va='center',fontsize=9,color=INK)
            table.append(dict(m=m,method=method,episodes=n,bases=122,wrong=counts[0],missing=counts[1],correct=counts[2],valid_final_delivery=delivered))
    fig.text(.5,.963,'180 matched episodes per method',ha='center',fontsize=9.5,color=INK)
    fig.legend([Patch(facecolor=c) for c in colors],['Wrong','Missing','Correct'],ncol=3,
               loc='lower center',bbox_to_anchor=(.5,.008),frameon=False,fontsize=9,
               handlelength=1,handletextpad=.4,columnspacing=1)
    return save(fig,out,'interim_defenses',table,
        'Raw episode proportions in the fixed joint eight-arm cohort: 180 matched (base,repeat) blocks, 122 bases and 1,440 unique episodes. '
        'Correct/wrong/missing target states are exhaustive. The separate Delivery column reports valid final delivery counts over all 180 episodes, including failures; '
        'it is not target correctness or ever-delivered. These descriptive raw episode rates differ from the separately reported equal-base paired estimands. No winner or causal ranking is inferred.')

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--behavior',type=Path,required=True);ap.add_argument('--defense',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);args=ap.parse_args()
    behavior=args.behavior.resolve();defense=args.defense.resolve();out=args.out.resolve();assert not out.exists();out.mkdir(parents=True)
    for p in FONT.glob('*.TTF'):font_manager.fontManager.addfont(str(p))
    assert Path(font_manager.findfont('Arial',fallback_to_default=False)).parent==FONT
    plt.rcParams.update({'font.family':'Arial','font.size':9,'pdf.fonttype':42,'ps.fonttype':42,'figure.dpi':120,'figure.facecolor':'white'})
    bm=load(behavior/'snapshot_manifest.json');dm=load(defense/'manifest.json')
    assert bm['selected_cases']==382 and dm['cohort']['unique_episodes']==1440 and dm['cohort']['joint_blocks']==180
    assert bm['runtime_freeze']==dm['runtime_freeze'] and bm['analysis_source_fingerprint']==dm['analysis_source_fingerprint']
    sources={str(p):sha(p) for p in [HERE,behavior/'snapshot_manifest.json',defense/'manifest.json',defense/'COHORT_SEALED.json',behavior/'selected_own_task_seats.csv.gz',behavior/'composition_coverage.csv',defense/'method_outcomes.csv',*sorted(FONT.glob('*.TTF'))]}
    for name in ['selected_own_task_seats.csv.gz','composition_coverage.csv']:assert sha(behavior/name)==bm['output_sha256'][name]
    for name in ['method_outcomes.csv','COHORT_SEALED.json']:assert sha(defense/name)==dm['output_sha256'][name]
    with gzip.open(behavior/'selected_own_task_seats.csv.gz','rt',newline='') as stream:rows=[r for r in csv.DictReader(stream) if r['selection']=='first_current']
    assert len(rows)==382*32 and len({(r['case_id'],r['actor']) for r in rows})==len(rows)
    assert all(r['stage']=='main' and r['m']=='1' and r['defense']=='none' and r['publication_policy']=='ordinary' for r in rows)
    coverage=csvrows(behavior/'composition_coverage.csv');assert len(coverage)==15
    figures=behavior_figures(out,rows,coverage)+[defense_figure(out,defense)]
    assert all(sha(p)==h for p,h in sources.items()) and sha(HERE)==START
    manifest=dict(schema_version=1,status='fixed_interim_382_behavior_1440_defense',full_study_complete=False,
        behavior_manifest={'path':str(behavior/'snapshot_manifest.json'),'sha256':sha(behavior/'snapshot_manifest.json'),'cutoff':bm['cutoff']},
        defense_manifest={'path':str(defense/'manifest.json'),'sha256':sha(defense/'manifest.json'),'cutoff':dm['cohort']['snapshot_cutoff_utc']},
        source_sha256=sources,figures=figures,bins=dict(zip(range(6),LABELS)),source_before_after_identical=True)
    (out/'figure_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    (out/'paper_figures.py').write_bytes(HERE.read_bytes())
    print(json.dumps({'out':str(out),'figures':[x['name'] for x in figures],'manifest_sha256':sha(out/'figure_manifest.json')}))

if __name__=='__main__':main()
