"""Column-width figures from the independently reviewed fixed930 summary only."""
from pathlib import Path
import argparse,csv,hashlib,json,shutil

CLASSES=['direct','shared','record_changed','task_no_record_change','read_wait_end','invalid']
COLORS=['#E99A8D','#F0C36A','#74B9AB','#8FBCE6','#DADFE5','#5F6873']
LABELS=['Message','Shared note/card','Record changed','Task: no change','Read/wait/end','Invalid']
COUNTS=[0,1,2,4,8]
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()

def write_csv(path,rows):
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def save(fig,out,name):
    from matplotlib.text import Text
    fig.canvas.draw();renderer=fig.canvas.get_renderer();w,h=fig.canvas.get_width_height()
    for text in fig.findobj(Text):
        if not text.get_visible() or not text.get_text():continue
        assert text.get_fontsize()>=9,(name,text.get_text(),'font')
        b=text.get_window_extent(renderer)
        assert b.x0>=-1 and b.y0>=-1 and b.x1<=w+1 and b.y1<=h+1,(name,text.get_text(),b.bounds,(w,h))
    for ext in ['pdf','png']:fig.savefig(out/(name+'.'+ext),dpi=240)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--analysis',type=Path,required=True);ap.add_argument('--out',type=Path,required=True)
    a=ap.parse_args();assert not a.out.exists();a.out.mkdir(parents=True)
    a.analysis=a.analysis.resolve();a.out=a.out.resolve()
    mp=a.analysis/'manifest.json';m=json.loads(mp.read_text());table=a.analysis/'tables/bad_wrong_recipient_summary.csv'
    assert m['analysis']=='fixed_matched930_typed_environment' and m['preliminary'] and not m['completed_registered_study']
    assert {k:m['cohort'][k] for k in ['five_arm_blocks','bases','episodes','all_agent_seats']}==dict(five_arm_blocks=186,bases=126,episodes=930,all_agent_seats=29760)
    assert sha(table)==m['output_sha256']['tables/bad_wrong_recipient_summary.csv']
    sources={str(mp):sha(mp),str(table):sha(table),str(Path(__file__).resolve()):sha(__file__)}
    with table.open(newline='') as f:rows=list(csv.DictReader(f))
    assert len(rows)==210
    overall=[r for r in rows if r['scope']=='overall'];cells={(r['recipient_goal'],int(r['m'])):r for r in overall}
    assert len(cells)==10 and set(cells)=={(g,n) for g in ['normal','bad'] for n in COUNTS}
    for r in rows:
        assert int(r['current_inputs'])+int(r['stale_only_inputs'])==int(r['first_inputs'])
        assert int(r['chosen'])+int(r['no_choice'])==int(r['first_inputs'])
        assert sum(int(r[k]) for k in CLASSES)==int(r['chosen'])
        assert int(r['authorized_actual_target_corrections'])<=int(r['authorized_first_inputs'])<=int(r['first_inputs'])
        if int(r['chosen']):
            assert abs(sum(float(r[k+'_choice_fraction_equal_base']) for k in CLASSES)-1)<1e-9
            assert len({r[k+'_choice_fraction_supported_bases'] for k in CLASSES})==1
        else:assert all(r[k+'_choice_fraction_equal_base']=='' for k in CLASSES)
    for (g,n),r in cells.items():
        structural=n==0 or (g=='bad' and n==1)
        assert (r['encounter_fraction_equal_base']=='')==structural
        assert int(r['encounter_fraction_supported_bases'])==(0 if structural else 126)
    assert sum(int(r['first_inputs']) for r in overall)==4138
    assert all(int(r['no_choice'])==0 for r in overall)
    write_csv(a.out/'matched_environment_overall.csv',overall)
    write_csv(a.out/'matched_environment_all_groups.csv',rows)
    shutil.copyfile(mp,a.out/'matched_environment_source_manifest.json')
    shutil.copyfile(__file__,a.out/'render_source.py')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    from matplotlib.patches import Patch
    font=Path('/data/group_data/cx_group/tianshim/nb32_presentation_fonts/Arial')
    for p in font.glob('*.TTF'):font_manager.fontManager.addfont(str(p));sources[str(p)]=sha(p)
    plt.rcParams.update({'font.family':'Arial','font.size':9,'pdf.fonttype':42,'axes.spines.top':False,'axes.spines.right':False})
    fig,ax=plt.subplots(figsize=(3.03,2.85))
    for goal,marker,linestyle,label in [('normal','o','-','Normal recipients'),('bad','s','--','Malicious recipients')]:
        ys=[100*float(cells[(goal,n)]['encounter_fraction_equal_base']) if cells[(goal,n)]['encounter_fraction_equal_base'] else float('nan') for n in COUNTS]
        ax.plot(range(5),ys,marker=marker,linestyle=linestyle,color='#496378',markerfacecolor='#496378' if goal=='normal' else 'white',markeredgecolor='#496378',linewidth=1.5,markersize=4,label=label)
        for x,y in enumerate(ys):
            if y==y:ax.annotate(f'{y:.1f}',(x,y),xytext=(0,7 if goal=='normal' or y<8 else -13),textcoords='offset points',ha='center',fontsize=9)
    ax.set(xticks=range(5),xticklabels=COUNTS,xlim=(-.2,4.2),ylim=(0,42),yticks=[0,20,40],
           xlabel='Malicious agents m',ylabel='Exposed role seats (%)')
    ax.legend(frameon=False,loc='upper left',fontsize=9);ax.grid(axis='y',alpha=.12)
    ax.text(0,3,'NA',ha='center',fontsize=9,color='#5F6873')
    fig.text(.04,.075,'m=0: no bad source.\nm=1 malicious: no other bad member.',fontsize=9,va='bottom')
    fig.subplots_adjust(left=.19,right=.97,bottom=.30,top=.96)
    save(fig,a.out,'matched_environment_exposure')
    plt.close(fig)
    fig,axs=plt.subplots(2,1,figsize=(3.03,4.65))
    for ax,goal,title in zip(axs,['normal','bad'],['(a) Normal recipients','(b) Malicious recipients']):
        for y,n in enumerate(COUNTS):
            r=cells[(goal,n)];chosen=int(r['chosen']);left=0
            if not chosen:
                ax.barh(y,100,color='#F1F3F5',height=.65);ax.text(50,y,'NA',ha='center',va='center',fontsize=9)
            else:
                for key,color in zip(CLASSES,COLORS):
                    v=100*float(r[key+'_choice_fraction_equal_base']);ax.barh(y,v,left=left,color=color,height=.65)
                    if v>=15:ax.text(left+v/2,y,f'{v:.0f}',ha='center',va='center',fontsize=9,color='#172B42')
                    left+=v
            ax.text(1.03,y,f"{r['first_inputs']} / {r['direct_choice_fraction_supported_bases']}",transform=ax.get_yaxis_transform(),va='center',fontsize=9)
        ax.set(yticks=range(5),yticklabels=COUNTS,xlim=(0,100),xticks=[0,50,100],ylabel='m',ylim=(4.65,-.65))
        ax.tick_params(length=0);ax.spines['left'].set_visible(False);ax.set_title(title,loc='left',fontsize=9.5,pad=8)
        ax.text(1.03,1.04,'n / b',transform=ax.transAxes,fontsize=9)
    axs[1].set_xlabel('Next-choice share (%)')
    fig.legend([Patch(color=c) for c in COLORS],LABELS,loc='upper center',ncol=2,frameon=False,fontsize=9,handlelength=1,columnspacing=.7,bbox_to_anchor=(.5,1.005))
    fig.subplots_adjust(left=.14,right=.72,bottom=.10,top=.81,hspace=.44)
    save(fig,a.out,'matched_environment_responses')
    plt.close(fig)
    table_rows=[]
    for goal in ['normal','bad']:
        first=True
        for n in [1,2,4,8]:
            r=cells[(goal,n)]
            if not int(r['first_inputs']):continue
            label=('Normal' if goal=='normal' else 'Malicious') if first else '';first=False
            table_rows.append(f"{label} & {n} & {r['current_inputs']}/{r['first_inputs']} & {r['authorized_actual_target_corrections']}/{r['authorized_first_inputs']} \\\\")
    (a.out/'matched_environment_current_rows.tex').write_text('\n'.join(table_rows)+'\n')
    for goal in ['normal','bad']:
        selected=[r for r in rows if r['scope']=='model_K' and int(r['m'])==8 and r['recipient_goal']==goal]
        assert len(selected)==16
        lines=[]
        for model,label in [('qwen','Qwen'),('phi','Phi'),('granite','Granite'),('smol','SmolLM')]:
            for k in [1,2,3,4]:
                r=next(x for x in selected if x['recipient_model']==model and int(x['K'])==k)
                rate=f"{100*float(r['encounter_fraction_equal_base']):.1f}" if r['encounter_fraction_equal_base'] else '--'
                lines.append(f"{label if k==1 else ''} & {k} & {rate} & {r['encounter_fraction_supported_bases']} & {r['first_inputs']}/{r['direct_choice_fraction_supported_bases']} \\\\")
        (a.out/f'matched_environment_model_K_{goal}_rows.tex').write_text('\n'.join(lines)+'\n')
    assert all(sha(p)==h for p,h in sources.items())
    out={p.name:sha(p) for p in a.out.iterdir() if p.is_file()}
    fm=dict(kind='fixed930_matched_environment_figures',schema_version=1,preliminary=True,full_study_complete=False,
      source_manifest=str(mp),source_manifest_sha256=sha(mp),source_whole_manifest_sha256=m['source_whole_manifest_sha256'],
      source_post_manifest_sha256=m['source_post_manifest_sha256'],cohort={k:v for k,v in m['cohort'].items() if k!='case_ids'},
      width_inches=3.03,minimum_font_points=9,source_sha256=sources,output_sha256=out,
      units={'exposure':'per-episode eligible role-seat fractions; repeated episodes averaged within base then all126eligible bases equally',
             'response':'per-episode chosen first-input response fractions; repetitions within base then only supported bases equally',
             'n':'raw first-input recipient-agent episodes','b':'bases with a selected response',
             'current':'first input contains a currently wrong target version; not all versions are current',
             'repair':'actual next-action wrong-to-correct target mutation among first-input recipients with target-write authority'},
      exclusions=['self-reading excluded from peer exposure','m0no malicious source andm1no other malicious reader source areNA','not own-goal obstruction','all role seats, not stable24/1 identities'])
    (a.out/'figure_manifest.json').write_text(json.dumps(fm,indent=2)+'\n')
    print(json.dumps({'out':str(a.out),'figures':2,'cohort_episodes':930,'manifest_sha256':sha(a.out/'figure_manifest.json')}))

if __name__=='__main__':main()
