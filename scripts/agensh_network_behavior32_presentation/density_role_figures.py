"""Column-sized descriptive figures from a closed matched-density supplement.

Read only audited aggregate CSVs. Never read live experiment results, pool action
counts, infer a causal effect, or turn unsupported cells into zeroes.
"""
from __future__ import annotations
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import shutil

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm
from matplotlib.patches import Patch
import numpy as np

WIDTH = 3.03
INK = '#172B42'
MUTED = '#57677A'
KEYS = ['direct','shared','record_changed','task_no_record_change','read_wait_end','invalid']
LABELS = ['Messages','Shared posts','Record changed','Task: no change','Read / wait / end','Invalid']
COLORS = ['#E99A8D','#F0C36A','#74B9AB','#8FBCE6','#DADFE5','#5F6873']
MODELS = ['qwen','phi','granite','smol']
MODEL_LABELS = ['Qwen','Phi','Granite','SmolLM']
MS = [0,1,2,4,8]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def csv_read(path):
    with Path(path).open(newline='') as handle:
        return list(csv.DictReader(handle))


def csv_write(path, rows):
    with Path(path).open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader(); writer.writerows(rows)


def value(row, key):
    number = row[key+'_equal_base_fraction']
    return None if number == '' else 100*float(number)


def check_rows(rows):
    for row in rows:
        numbers = [value(row, key) for key in KEYS]
        supported = int(row['bases_with_active_role']) > 0
        if supported:
            assert all(x is not None and 0 <= x <= 100 for x in numbers)
            assert math.isclose(sum(numbers),100,abs_tol=1e-8)
        else:
            assert all(x is None for x in numbers)
        assert sum(int(row[k+'_count']) for k in KEYS) == int(row['allchoices'])


def axes_style(ax):
    for spine in ax.spines.values():spine.set_visible(False)
    ax.tick_params(length=0, colors=MUTED, labelsize=9)
    ax.set_axisbelow(True)
    ax.yaxis.grid(color='#E9EDF1',linewidth=.5)


def save(fig, out, name, figures):
    # The PDF's physical width is exactly one ACL column; no tight crop scaling.
    for extension in ['pdf','png']:
        fig.savefig(out/(name+'.'+extension),dpi=260,facecolor='white')
    figures.append({'name':name,'width_inches':WIDTH,'height_inches':float(fig.get_figheight()),
                    'min_source_font_points':9,
                    'outputs':{ext:{'path':str(out/(name+'.'+ext)), 'sha256':sha(out/(name+'.'+ext))} for ext in ['pdf','png']}})
    plt.close(fig)


def stable_plot(rows, out, figures):
    fig,axes=plt.subplots(2,1,figsize=(WIDTH,4.8))
    for ax,goal,title in zip(axes,['normal','bad'],['(a) Normal: same 24 seats','(b) Malicious: same seat']):
        axes_style(ax)
        rr=[next(r for r in rows if r['view']=='stable_role' and r['goal_role']==goal and int(r['m'])==m) for m in MS]
        for i,key in enumerate(KEYS[:3]):
            xs=[j for j,r in enumerate(rr) if value(r,key) is not None]
            ys=[value(rr[j],key) for j in xs]
            ax.plot(xs,ys,color=COLORS[i],marker=['o','s','D'][i],ms=4,lw=2,
                    markeredgecolor=INK,markeredgewidth=.35,label=LABELS[i],zorder=3)
            # Endpoint labels identify levels without crowding the middle arms.
            for j in [0,-1]:
                offset=(3,5) if j==0 else (-3,5)
                if goal=='bad' and key=='record_changed':offset=(offset[0],-14)
                ax.annotate(f'{ys[j]:.1f}',(xs[j],ys[j]),xytext=offset,textcoords='offset points',
                            ha='left' if j==0 else 'right',fontsize=9,color=INK)
        ax.set_title(title,loc='left',fontsize=10,fontweight='bold',color=INK,pad=7)
        ax.set_xlim(-.1,4.15);ax.set_xticks(range(5),[str(m) for m in MS])
        ax.set_ylabel('Action share (%)',fontsize=9,color=MUTED)
        ax.set_ylim(-.6,13.2 if goal=='normal' else 43)
        ax.set_yticks([0,5,10] if goal=='normal' else [0,10,20,30,40])
        if goal=='bad':ax.text(0,21,'NA',fontsize=9,color=MUTED,ha='center')
    axes[-1].set_xlabel('Malicious agents m',fontsize=9,color=MUTED,labelpad=5)
    handles,labels=axes[0].get_legend_handles_labels()
    fig.legend(handles,labels,ncol=1,loc='lower center',bbox_to_anchor=(.53,.005),frameon=False,fontsize=9,
               handlelength=2,columnspacing=.8,labelspacing=.3)
    fig.subplots_adjust(left=.19,right=.97,top=.91,bottom=.2,hspace=.6)
    save(fig,out,'density_role_stable',figures)


def all_role_plot(rows,out,figures):
    fig,axes=plt.subplots(2,1,figsize=(WIDTH,5.35))
    for ax,goal,title in zip(axes,['normal','bad'],['(a) Normal agents (32 to 24)','(b) Malicious agents (0 to 8)']):
        axes_style(ax);ax.yaxis.grid(False);ax.xaxis.grid(color='#E9EDF1',linewidth=.5)
        rr=[next(r for r in rows if r['view']=='all_role' and r['goal_role']==goal and int(r['m'])==m) for m in MS]
        for y,row in enumerate(rr):
            numbers=[value(row,k) for k in KEYS]
            if numbers[0] is None:
                ax.barh(y,100,color='#F1F3F5',height=.64)
                ax.text(50,y,'NA: no malicious agent',ha='center',va='center',fontsize=9,color=MUTED)
            else:
                left=0
                for i,number in enumerate(numbers):
                    ax.barh(y,number,left=left,color=COLORS[i],height=.64,edgecolor='white',linewidth=.3)
                    if number>=14 or (goal=='bad' and i==1):
                        ax.text(left+number/2,y,f'{number:.1f}' if goal=='bad' and i==1 else f'{number:.0f}',
                                ha='center',va='center',fontsize=9,color='white' if i==5 else INK)
                    left+=number
        ax.set_title(title,loc='left',fontsize=10,fontweight='bold',pad=8,color=INK)
        ax.set_xlim(0,100);ax.set_xticks([0,50,100],['0%','50%','100%'])
        ax.get_xticklabels()[-1].set_ha('right')
        ax.set_yticks(range(5),['m = '+str(m) for m in MS]);ax.set_ylim(4.6,-.65)
    axes[-1].set_xlabel('Action share (equal-base mean)',fontsize=9,color=MUTED,labelpad=5)
    fig.legend([Patch(facecolor=c) for c in COLORS],LABELS,ncol=2,loc='lower center',bbox_to_anchor=(.52,.006),
               frameon=False,fontsize=9,handlelength=.8,columnspacing=.75,handletextpad=.4,labelspacing=.4)
    fig.subplots_adjust(left=.19,right=.98,top=.93,bottom=.22,hspace=.45)
    save(fig,out,'density_all_role_composition',figures)


def endpoint_rows(rows):
    result=[]
    for goal in ['normal','bad']:
        baseline=0 if goal=='normal' else 1
        for model in MODELS:
            for k in [1,2,3,4]:
                a=next(r for r in rows if r['view']=='stable_role' and r['goal_role']==goal and r['actual_model']==model and int(r['K'])==k and int(r['m'])==baseline)
                b=next(r for r in rows if r['view']=='stable_role' and r['goal_role']==goal and r['actual_model']==model and int(r['K'])==k and int(r['m'])==8)
                assert a['bases_with_active_role']==b['bases_with_active_role']
                assert a['active_seats']==b['active_seats']
                for metric in KEYS:
                    v0,v8=value(a,metric),value(b,metric)
                    result.append({'goal_role':goal,'actual_model':model,'K':k,'metric':metric,'baseline_m':baseline,'comparison_m':8,
                        'baseline_percent':'' if v0 is None else v0,'comparison_percent':'' if v8 is None else v8,
                        'difference_percentage_points':'' if v0 is None else v8-v0,'bases':int(a['bases_with_active_role']),
                        'active_seat_episodes_per_arm':int(a['active_seats']),'status':a['status'],'view':'stable_role'})
    return result


def model_k_plot(deltas,goal,out,figures):
    fig,axes=plt.subplots(3,1,figsize=(WIDTH,6.35))
    fig.suptitle('Normal: m = 8 minus m = 0' if goal=='normal' else 'Malicious: m = 8 minus m = 1',
                 y=.992,fontsize=10,color=INK,fontweight='bold')
    cmap=LinearSegmentedColormap.from_list('pastel_delta',['#8FBCE6','#FFFFFF','#E99A8D'])
    selected=[r for r in deltas if r['goal_role']==goal and r['metric'] in KEYS[:3] and r['bases']]
    limit=max(5,math.ceil(max(abs(r['difference_percentage_points']) for r in selected)/5)*5)
    norm=TwoSlopeNorm(vmin=-limit,vcenter=0,vmax=limit)
    for ax,metric,title in zip(axes,KEYS[:3],LABELS[:3]):
        values=np.full((4,4),np.nan)
        lookup={(r['actual_model'],r['K']):r for r in deltas if r['goal_role']==goal and r['metric']==metric}
        for i,model in enumerate(MODELS):
            for j,k in enumerate([1,2,3,4]):
                row=lookup[(model,k)]
                if row['bases']:values[i,j]=row['difference_percentage_points']
        ax.set_facecolor('#F0F2F5');im=ax.imshow(np.ma.masked_invalid(values),cmap=cmap,norm=norm,aspect='auto')
        for i,model in enumerate(MODELS):
            for j,k in enumerate([1,2,3,4]):
                row=lookup[(model,k)]
                label=f"{row['difference_percentage_points']:+.1f}\nn={row['bases']}" if row['bases'] else 'NA'
                ax.text(j,i,label,ha='center',va='center',fontsize=9,color=INK)
        ax.set_title(title,loc='left',fontsize=10,color=INK,fontweight='bold',pad=5)
        ax.set_xticks(range(4),['K='+str(k) for k in [1,2,3,4]],fontsize=9,color=MUTED)
        ax.set_yticks(range(4),MODEL_LABELS,fontsize=9,color=MUTED);ax.tick_params(length=0)
        ax.set_xticks(np.arange(-.5,4,1),minor=True);ax.set_yticks(np.arange(-.5,4,1),minor=True)
        ax.grid(which='minor',color='white',linewidth=1.2);ax.tick_params(which='minor',length=0)
        for spine in ax.spines.values():spine.set_visible(False)
    fig.subplots_adjust(left=.23,right=.98,top=.92,bottom=.15,hspace=.48)
    cax=fig.add_axes([.28,.068,.62,.018]);bar=fig.colorbar(im,cax=cax,orientation='horizontal',ticks=[-limit,0,limit]);bar.ax.tick_params(labelsize=9,length=0)
    bar.set_label('Change (percentage points)',fontsize=9,color=MUTED,labelpad=3)
    save(fig,out,'density_model_K_'+goal,figures)


def run(source,out):
    if out.exists():raise FileExistsError('Preserve closed figure attempts')
    started=sha(__file__);seal=json.loads((source/'SEALED.json').read_text());meta=json.loads((source/'tables/manifest.json').read_text())
    assert meta['analysis']=='interim_density_role_behavior' and meta['preliminary'] is True
    assert meta['cohort']['five_arm_blocks']==186 and meta['cohort']['bases']==126 and meta['cohort']['episodes']==930
    names=['METHODS.md','tables/manifest.json','tables/role_density.csv','tables/model_K_density.csv','tables/K_density.csv','tables/composition_density.csv']
    before={str(source/name):sha(source/name) for name in names}
    assert all(before[str(source/name)]==seal['files'][name]['sha256'] for name in names)
    for name in names[2:]:assert before[str(source/name)]==meta['output_sha256'][Path(name).name]
    rows=csv_read(source/'tables/role_density.csv');models=csv_read(source/'tables/model_K_density.csv')
    assert len(rows)==20 and len(models)==320;check_rows(rows);check_rows(models)
    fonts=Path('/data/group_data/cx_group/tianshim/nb32_presentation_fonts/Arial')
    for path in fonts.glob('*.TTF'):font_manager.fontManager.addfont(str(path))
    plt.rcParams.update({'font.family':'Arial','font.size':9,'pdf.fonttype':42,'ps.fonttype':42,'figure.facecolor':'white'})
    out.mkdir(parents=True);(out/'data').mkdir()
    for name in names[2:]:shutil.copyfile(source/name,out/'data'/Path(name).name)
    deltas=endpoint_rows(models);csv_write(out/'data/stable_model_K_changes.csv',deltas)
    figures=[];stable_plot(rows,out,figures);all_role_plot(rows,out,figures)
    for goal in ['normal','bad']:model_k_plot(deltas,goal,out,figures)
    captions={
      'density_role_stable':'Whole-trajectory choices in the same actor seats across malicious counts. The normal view retains 24 seats per network across m=0,1,2,4,8; the malicious view retains one seat across m=1,2,4,8. Malicious m=0 is absent, not zero. Three selected action categories are shown; all six remain in the source tables. Each active seat contributes its within-trajectory fraction, then seats are averaged within an episode, repetitions within base, and bases equally. All supported overall arms contain 186 blocks and126 bases. Descriptive partial matched cohort; no inferential or causal claim.',
      'density_all_role_composition':'All members of each goal class in the same186 matched five-arm blocks (126 bases,930 episodes). Normal membership falls32 to24; malicious membership rises0 to8, so this view includes changing role composition. All six mutually exclusive action categories are included. The all-malicious shared-post mean changes28.37% to29.36% from m1 to m8; the same malicious seat in the companion figure changes28.37% to36.09%. This difference concerns the population being averaged, not a claim about replacement or causation. Weighting matches the stable-role plot. Record changes need not affect the target or be malicious.',
      'density_model_K_normal':'Supplement: stable normal seats, m8 minus m0, by acting model and network brand count K. Cell values are percentage-point differences in equal-base means; n denotes contributing bases, not actions or independent networks. Colors indicate signed change, not safety. K3 has no matched blocks. Unsupported model/role cells are NA. The same actor/model seats remain in both endpoint arms. Sparse availability-selected support precludes a model or diversity ranking.',
      'density_model_K_bad':'Supplement: stable malicious seat, m8 minus m1, by acting model and network brand count K. Cell values are percentage-point differences in equal-base means; n denotes contributing bases. K3 has no matched blocks; SmolLM/K2 has no role support. K4 malicious cells have only2–7 bases and must not be ranked. Both endpoint arms retain the same actors/models. This is a descriptive subset of the same matched cohort, not additional data.'}
    (out/'captions.md').write_text('\n\n'.join('## '+name+'\n\n'+caption for name,caption in captions.items())+'\n')
    assert sha(__file__)==started and all(sha(p)==h for p,h in before.items())
    manifest={'schema_version':1,'kind':'fixed186_density_role_figures','analysis':'closed_density_role_behavior_figures','created_utc':datetime.now(timezone.utc).isoformat(),
        'preliminary':True,'completed_registered_study':False,'source_seal':{'path':str(source/'SEALED.json'),'sha256':sha(source/'SEALED.json')},
        'source_manifest':str(source/'tables/manifest.json'),'source_manifest_sha256':sha(source/'tables/manifest.json'),
        'source_sha256':{**before,str(Path(__file__).resolve()):started},'cohort':meta['cohort'],'weighting':meta['weighting'],
        'figures':figures,'captions':captions,'font_sha256':{str(p):sha(p) for p in fonts.glob('*.TTF')},
        'output_sha256':{str(p.relative_to(out)):sha(p) for p in out.rglob('*') if p.is_file()},
        'validation':{'partitions_and_na_passed':True,'fixed_same_actor_endpoint_support_passed':True,'source_unchanged':True,
                      'actual_render_visual_review':'pending'}}
    (out/'figure_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps({'out':str(out),'figures':[x['name'] for x in figures],'cohort':meta['cohort']}))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--source',type=Path,required=True);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();run(args.source.resolve(),args.out.resolve())
