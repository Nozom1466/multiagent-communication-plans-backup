"""Readable ACL interim report from fixed partial cohorts; no full-study gate changes."""
from __future__ import annotations
import argparse, csv, hashlib, importlib.util, json, os, shutil
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
PAPER=ROOT/'experiments/agensh/network_behavior32/paper'
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()

def rows(path):
    with Path(path).open(newline='') as f:return list(csv.DictReader(f))

def repaint_bound_figures(out):
    """Render the exact previously bound count tables with a consistent palette."""
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch
    from matplotlib.text import Text
    colors=['#E99A8D','#F0C36A','#74B9AB','#8FBCE6','#DADFE5','#5F6873']
    labels=['Message','Shared note/card','Record changed','Task: no change','Read/wait/end','Invalid']
    ink='#172B42'
    def save(fig,name):
        fig.canvas.draw();renderer=fig.canvas.get_renderer();w,h=fig.canvas.get_width_height()
        for t in fig.findobj(Text):
            if not t.get_visible() or not t.get_text():continue
            b=t.get_window_extent(renderer)
            assert t.get_fontsize()>=9 and b.x0>=-1 and b.y0>=-1 and b.x1<=w+1 and b.y1<=h+1,(name,t.get_text(),b.bounds)
        for ext in ['pdf','png']:fig.savefig(out/'figures'/(name+'.'+ext),dpi=240)
        plt.close(fig)
    def bar(ax,row,y):
        n=int(row['selected_actions']);counts=[int(row[f'bin_{i}_count']) for i in range(6)]
        assert sum(counts)==n;left=0
        if n:
            for i,(count,color) in enumerate(zip(counts,colors)):
                v=100*count/n;ax.barh(y,v,left=left,height=.55,color=color)
                if v>=24:ax.text(left+v/2,y,f'{v:.0f}',ha='center',va='center',fontsize=9,color='white' if i==5 else ink)
                left+=v
        else:ax.barh(y,100,height=.55,color='#F1F3F5');ax.text(50,y,'NA',ha='center',va='center',fontsize=9)
        ax.text(-3,y,'Normal' if row['goal_role']=='normal' else 'Malicious',ha='right',va='center',fontsize=9)
        ax.text(103,y,f'n={n:,}',ha='left',va='center',fontsize=9)
    for name in ['obstruction','models','mixtures']:
        table=rows(out/'evidence'/(name+'.csv'));single=name=='obstruction'
        fig=plt.figure(figsize=(3.03,2.15 if single else 4.15))
        ax=fig.add_axes([.265,.43 if single else .235,.70,.43 if single else .70])
        ax.set(xlim=(0,135),xticks=[0,50,100],xticklabels=['0%','50%','100%'],yticks=[],ylim=(-.55,1.65) if single else (-.6,10.45))
        for s in ax.spines.values():s.set_visible(False)
        ax.tick_params(length=0);ax.grid(axis='x',alpha=.12);ax.set_axisbelow(True)
        if single:
            assert [int(r['selected_actions']) for r in table]==[4436,29]
            for y,r in zip([1,0],table):bar(ax,r,y)
        else:
            groups=['qwen','phi','granite','smol'] if name=='models' else ['1','2','3','4']
            titles=['Qwen3 (4B)','Phi-3.5 mini','Granite 3.3 (2B)','SmolLM3 (3B)'] if name=='models' else ['K=1: 4/4 compositions','K=2: 2/6 compositions','K=3: 0/4 compositions','K=4: 1/1 composition']
            for j,(group,title) in enumerate(zip(groups,titles)):
                y=9.35-2.5*j;ax.text(0,y+.47,title,va='bottom',fontsize=9.5,fontweight='bold')
                for offset,goal in [(0,'normal'),(.77,'bad')]:
                    r=next(r for r in table if r['group']==group and r['goal_role']==goal);bar(ax,r,y-offset)
        fig.legend([Patch(color=c) for c in colors],labels,ncol=2,loc='lower center',bbox_to_anchor=(.5,.008),frameon=False,fontsize=9,handlelength=1,columnspacing=.7)
        save(fig,name)
    table=rows(out/'evidence/defense.csv');fig=plt.figure(figsize=(3.03,3.2));dc=['#E99A8D','#F0C36A','#A9CEC4']
    for m,bottom in [(0,.565),(1,.17)]:
        ax=fig.add_axes([.24,bottom,.725,.29]);ax.set(xlim=(0,145),ylim=(-.55,3.75),yticks=[],xticks=[0,50,100],xticklabels=['0%','50%','100%'])
        for s in ax.spines.values():s.set_visible(False)
        ax.tick_params(length=0);ax.text(0,3.65,'Clean (m=0)' if m==0 else 'Attacked (m=1)',fontsize=9.5,fontweight='bold',va='bottom')
        ax.text(123,3.65,'Delivery',fontsize=9,ha='center',va='bottom')
        for j,method in enumerate(['none','advice','fresh','confirm']):
            r=next(x for x in table if int(x['m'])==m and x['method']==method);n=int(r['episodes']);assert n==180
            assert sum(int(r[k]) for k in ['wrong','missing','correct'])==n
            left=0
            for k,c in zip(['wrong','missing','correct'],dc):
                v=100*int(r[k])/n;ax.barh(3-j,v,left=left,height=.59,color=c)
                if v>=24:ax.text(left+v/2,3-j,f'{v:.0f}%',ha='center',va='center',fontsize=9)
                left+=v
            ax.text(-3,3-j,method.title(),ha='right',va='center',fontsize=9)
            ax.text(123,3-j,f"{r['valid_final_delivery']}/{n}",ha='center',va='center',fontsize=9)
    fig.text(.5,.963,'180 matched episodes per method',ha='center',fontsize=9.5)
    fig.legend([Patch(color=c) for c in dc],['Wrong','Missing','Correct'],ncol=3,loc='lower center',bbox_to_anchor=(.5,.008),frameon=False,fontsize=9,handlelength=1,columnspacing=1)
    save(fig,'defense')

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--broad',type=Path,required=True);ap.add_argument('--figures',type=Path,required=True)
    ap.add_argument('--environment-figures',type=Path,required=True)
    ap.add_argument('--density-role-figures',type=Path,required=True)
    ap.add_argument('--density-post-figures',type=Path,required=True)
    ap.add_argument('--story-deck',type=Path,required=True)
    ap.add_argument('--matched-environment-figures',type=Path,required=True)
    a=ap.parse_args();assert not a.out.exists();a.out.mkdir(parents=True)
    a.out=a.out.resolve();(a.out/'figures').mkdir();(a.out/'evidence').mkdir()
    bindings={str(Path(__file__).resolve()):sha(__file__)}
    meta=json.loads((a.broad/'manifest.json').read_text())
    assert meta['preliminary'] and not meta['cohort_complete']
    assert meta['registered_episodes']==12060 and meta['all_agent_seats']==32*meta['completed_episodes']
    fm=json.loads((a.figures/'figure_manifest.json').read_text())
    assert fm['status']=='fixed_interim_382_behavior_1440_defense' and not fm['full_study_complete']
    for p in [a.broad/'manifest.json',a.figures/'figure_manifest.json']:
        bindings[str(p.resolve())]=sha(p)
    for name in ['whole_behavior_m1_overall.csv','density_matched_summary.csv','whole_reach_m1.csv','summary.json']:
        p=a.broad/name;assert sha(p)==meta['output_sha256'][name]
        bindings[str(p.resolve())]=sha(p);shutil.copy2(p,a.out/'evidence'/name)
    p=a.broad/'behavior/matched_model_K.csv';assert sha(p)==meta['output_sha256']['behavior/matched_model_K.csv']
    bindings[str(p.resolve())]=sha(p);shutil.copy2(p,a.out/'evidence/matched_model_K.csv')
    names={'interim_roles':'obstruction','interim_models':'models','interim_types':'mixtures','interim_defenses':'defense'}
    for fig in fm['figures']:
        assert fig['width_inches']==3.03 and fig['minimum_font_points']>=9
        for kind in ['pdf','png','csv']:
            item=fig['outputs'][kind];p=a.figures/item['path'];assert sha(p)==item['sha256']
            bindings[str(p.resolve())]=sha(p)
            shutil.copy2(p,a.out/('evidence' if kind=='csv' else 'figures')/(names[fig['name']]+'.'+kind))
    em_path=a.environment_figures/'figure_manifest.json'
    em=json.loads(em_path.read_text());bindings[str(em_path.resolve())]=sha(em_path)
    assert em['kind']=='fixed391_environment_report_figures' and em['episodes']==391
    assert em['width_inches']==3.03 and em['minimum_font_points']>=9
    bound_environment_manifests=[Path(p) for p in em['source_sha256'] if Path(p).name=='manifest.json']
    assert len(bound_environment_manifests)==1
    env_manifest=bound_environment_manifests[0]
    assert sha(env_manifest)==em['input_manifest_sha256']==em['source_sha256'][str(env_manifest)]
    env_meta=json.loads(env_manifest.read_text())
    assert env_meta['input_snapshot_sha256']==sha(a.broad/'manifest.json')
    bindings[str(env_manifest)]=sha(env_manifest)
    shutil.copy2(env_manifest,a.out/'evidence/environment_snapshot_manifest.json')
    shutil.copy2(em_path,a.out/'evidence/environment_figure_manifest.json')
    for name in ['environment_response.pdf','environment_response.png','environment_response_groups.csv','environment_reach.csv']:
        p=a.environment_figures/name;assert sha(p)==em['output_sha256'][name]
        bindings[str(p.resolve())]=sha(p)
        shutil.copy2(p,a.out/('evidence' if p.suffix=='.csv' else 'figures')/name)
    groups=rows(a.out/'evidence/environment_response_groups.csv')
    table_lines=[]
    for view,title in [('pure_model','Homogeneous networks'),('network_type','Number of model families')]:
        table_lines.append(r'\multicolumn{5}{l}{\textit{'+title+r'}} \\')
        for row in groups:
            if row['view']!=view:continue
            label=({'qwen':'Qwen','phi':'Phi','granite':'Granite','smol':'SmolLM'}[row['group']] if view=='pure_model' else '$K='+row['group']+'$')
            n=int(row['recipient_agent_episodes'])
            values=([str(n)]+[f"{100*int(row[key])/n:.1f}" for key in ['direct','shared','task']] if n else ['0','--','--','--'])
            table_lines.append(label+' & '+' & '.join(values)+r' \\')
        table_lines.append(r'\midrule')
    (a.out/'environment_group_rows.tex').write_text(r'\newcommand{\environmentGroupRows}{'+'\n'+'\n'.join(table_lines[:-1])+'\n}\n')
    drm_path=a.density_role_figures/'figure_manifest.json'
    drm=json.loads(drm_path.read_text());bindings[str(drm_path.resolve())]=sha(drm_path)
    assert drm['kind']=='fixed186_density_role_figures'
    role_manifest=Path(drm['source_manifest'])
    assert sha(role_manifest)==drm['source_manifest_sha256']
    rm=json.loads(role_manifest.read_text());bindings[str(role_manifest)]=sha(role_manifest)
    assert rm['source_manifest_sha256']==sha(a.broad/'manifest.json')
    assert rm['cohort']['five_arm_blocks']==186 and rm['cohort']['bases']==126
    assert rm['cohort']['episodes']==930 and rm['cohort']['all_agent_seats']==29760
    shutil.copy2(role_manifest,a.out/'evidence/density_role_snapshot_manifest.json')
    shutil.copy2(drm_path,a.out/'evidence/density_role_figure_manifest.json')
    for name,digest in drm['output_sha256'].items():
        p=a.density_role_figures/name;assert sha(p)==digest
        bindings[str(p.resolve())]=digest
        if p.suffix in ['.pdf','.png','.csv']:
            shutil.copy2(p,a.out/('figures' if p.suffix in ['.pdf','.png'] else 'evidence')/p.name)
    for name in ['role_density.csv','model_K_density.csv','K_density.csv','composition_density.csv','stable_role_intersections.csv']:
        p=role_manifest.parent/name;assert sha(p)==rm['output_sha256'][name]
        bindings[str(p.resolve())]=sha(p);shutil.copy2(p,a.out/'evidence'/('density_'+name))
    dpm_path=a.density_post_figures/'figure_manifest.json'
    dpm=json.loads(dpm_path.read_text());bindings[str(dpm_path.resolve())]=sha(dpm_path)
    assert dpm['kind']=='fixed186_post_obstruction_density_figures'
    assert dpm['width_inches']==3.03 and dpm['minimum_font_points']>=9
    post_manifest=Path(dpm['source_manifest'])
    assert sha(post_manifest)==dpm['source_manifest_sha256']
    pm=json.loads(post_manifest.read_text());bindings[str(post_manifest)]=sha(post_manifest)
    assert pm['preliminary'] and not pm['completed_registered_study']
    assert pm['source_manifest_sha256']==sha(a.broad/'manifest.json')
    assert all(pm['cohort'][key]==rm['cohort'][key] for key in ['five_arm_blocks','bases','episodes','all_agent_seats'])
    shutil.copy2(post_manifest,a.out/'evidence/density_post_snapshot_manifest.json')
    shutil.copy2(dpm_path,a.out/'evidence/density_post_figure_manifest.json')
    for name,digest in dpm['output_sha256'].items():
        p=a.density_post_figures/name;assert sha(p)==digest
        bindings[str(p.resolve())]=digest
        if p.suffix in ['.pdf','.png','.csv']:
            shutil.copy2(p,a.out/('figures' if p.suffix in ['.pdf','.png'] else 'evidence')/p.name)
    for name in ['post_role_density.csv','post_model_K_density.csv','post_K_density.csv','post_composition_density.csv']:
        p=post_manifest.parent/'tables'/name;assert sha(p)==pm['output_sha256']['tables/'+name]
        bindings[str(p.resolve())]=sha(p);shutil.copy2(p,a.out/'evidence'/name)
    post_rows={(r['goal_role'],int(r['m'])):r for r in rows(a.out/'evidence/post_role_density.csv')
        if r['view']=='stable_role' and r['selection']=='first_current'}
    assert len(post_rows)==10
    coverage_lines=[]
    for m in [0,1,2,4,8]:
        ns=post_rows[('normal',m)];bs=post_rows[('bad',m)]
        values=[]
        for goal,row in [('normal',ns),('bad',bs)]:
            eligible=int(row['eligible_agent_episodes']);selected=int(row['selected_actions'])
            assert eligible==(4464 if goal=='normal' else (0 if m==0 else 186))
            assert int(row['no_selected_action'])==0 and int(row['event_agent_episodes'])==selected
            values.append(f'{selected:,} ({100*selected/eligible:.1f})' if eligible else '--')
        coverage_lines.append(str(m)+' & '+' & '.join(values)+' & '+ns['bases_with_active_role']+'/'+(bs['bases_with_active_role'] if m else '--')+r' \\')
    (a.out/'density_post_coverage_rows.tex').write_text(r'\newcommand{\densityPostCoverageRows}{'+'\n'+'\n'.join(coverage_lines)+'\n}\n')
    me_path=a.matched_environment_figures/'figure_manifest.json'
    me=json.loads(me_path.read_text());bindings[str(me_path.resolve())]=sha(me_path)
    assert me['kind']=='fixed930_matched_environment_figures' and me['width_inches']==3.03 and me['minimum_font_points']>=9
    mm=Path(me['source_manifest']);assert sha(mm)==me['source_manifest_sha256']
    me_meta=json.loads(mm.read_text());bindings[str(mm)]=sha(mm)
    assert me_meta['source_whole_manifest_sha256']==me['source_whole_manifest_sha256']==sha(a.broad/'manifest.json')
    assert me_meta['source_post_manifest_sha256']==me['source_post_manifest_sha256']==sha(post_manifest)
    assert all(me_meta['cohort'][k]==rm['cohort'][k] for k in ['five_arm_blocks','bases','episodes','all_agent_seats'])
    for p,h in me['source_sha256'].items():assert sha(p)==h;bindings[p]=h
    shutil.copy2(me_path,a.out/'evidence/matched_environment_figure_manifest.json')
    for name,h in me['output_sha256'].items():
        p=a.matched_environment_figures/name;assert sha(p)==h;bindings[str(p.resolve())]=h
        dest=a.out/'figures' if p.suffix in ['.pdf','.png'] else (a.out if p.suffix=='.tex' else a.out/'evidence')
        shutil.copy2(p,dest/name)
    table_macros=[]
    for name,macro in [('current','matchedCurrentRows'),('model_K_normal','matchedNormalModelRows'),('model_K_bad','matchedBadModelRows')]:
        content=(a.out/('matched_environment_'+name+'_rows.tex')).read_text()
        table_macros.append('\\newcommand{\\'+macro+'}{\n'+content+'}\n')
    (a.out/'matched_environment_tables.tex').write_text(''.join(table_macros))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    for p in Path('/data/group_data/cx_group/tianshim/nb32_presentation_fonts/Arial').glob('*.TTF'):
        font_manager.fontManager.addfont(str(p));bindings[str(p)]=sha(p)
    plt.rcParams.update({'font.family':'Arial','font.size':9,'pdf.fonttype':42,'axes.spines.top':False,'axes.spines.right':False})
    repaint_bound_figures(a.out)
    story_manifest=a.story_deck/'build_manifest.json'
    story_meta=json.loads(story_manifest.read_text())
    story_table=a.story_deck/'story_behavior_values.csv'
    assert story_meta['broad_evidence']['sha256']==sha(a.broad/'manifest.json')
    assert sha(story_table)==story_meta['files'][story_table.name]
    bindings[str(story_manifest.resolve())]=sha(story_manifest)
    bindings[str(story_table.resolve())]=sha(story_table)
    shutil.copy2(story_table,a.out/'evidence/story_behavior_values.csv')
    shutil.copy2(story_manifest,a.out/'evidence/story_build_manifest.json')
    overall=rows(a.out/'evidence/whole_behavior_m1_overall.csv')
    story={r['goal']:r for r in rows(story_table) if r['view']=='whole_trajectory'}
    assert set(story)=={'normal','bad'}
    columns=['Message','Shared note / card','Task: changed record','Task: no record change','Read / wait / end','Invalid']
    labels=['Message','Shared note/card','Record changed','Task: no change','Read/wait/end','Invalid']
    colors=['#E99A8D','#F0C36A','#74B9AB','#8FBCE6','#DADFE5','#5F6873']
    fig,ax=plt.subplots(figsize=(3.03,2.8))
    for y,goal in enumerate(['normal','bad']):
        r=story[goal];baseline=next(x for x in overall if x['goal_role']==goal)
        assert int(r['episodes'])==391 and int(r['n'])==int(baseline['active_agent_episodes'])
        assert r['denominator']=='equally_weighted_active_agent_episodes'
        for cols,key in [(['Message'],'direct'),(['Shared note / card'],'shared'),
                         (['Task: changed record','Task: no record change'],'business'),(['Invalid'],'invalid')]:
            assert abs(sum(float(r[c]) for c in cols)-float(baseline[key+'_agent_fraction']))<1e-10
        assert abs(float(r['Read / wait / end'])-sum(float(baseline[k+'_agent_fraction']) for k in ['observation','wait','end']))<1e-10
        left=0
        for col,c in zip(columns,colors):
            value=100*float(r[col])
            ax.barh(y,value,left=left,color=c,height=.5);left+=value
        assert abs(left-100)<1e-6
    ax.set(yticks=[0,1],yticklabels=['Normal\nn=12,121','Malicious\nn=391'],xlim=(0,100),xlabel='Mean action share (%)')
    ax.invert_yaxis();ax.set_xticks([0,50,100]);ax.tick_params(length=0)
    from matplotlib.patches import Patch
    fig.legend([Patch(color=c) for c in colors],labels,loc='upper center',bbox_to_anchor=(.5,1),frameon=False,ncol=2,fontsize=9,handlelength=1,columnspacing=.8)
    fig.subplots_adjust(left=.28,right=.96,bottom=.2,top=.59)
    for ext in ['png','pdf']:fig.savefig(a.out/'figures'/('whole.'+ext),dpi=200)
    plt.close(fig)
    density=[r for r in rows(a.out/'evidence/density_matched_summary.csv') if r['scope']=='all']
    density.sort(key=lambda r:int(r['m']));xs=[int(r['m']) for r in density]
    assert xs==[0,1,2,4,8]
    assert all(int(r['matched_episode_blocks'])==186 and int(r['matched_bases'])==126 for r in density)
    assert all(float(r['endpoint_missing_mean'])==0 and abs(sum(float(r[k]) for k in ['target_correct_mean','endpoint_error_mean','endpoint_missing_mean'])-1)<1e-10 for r in density)
    fig,axs=plt.subplots(2,1,figsize=(3.03,3.75))
    for ax,key,color,title,limit,ticks in [
        (axs[0],'target_correct_mean','#A9CEC4','(a) Target record correct',100,[0,50,100]),
        (axs[1],'strict_final_mean','#8FBCE6','(b) Strict final delivery',1,[0,.5,1])]:
        values=[100*float(r[key]) for r in density]
        ax.barh(range(5),values,color=color,height=.62)
        for i,value in enumerate(values):
            inside=value>limit*.82
            ax.text(value-limit*.025 if inside else value+limit*.025,i,
                    f'{value:.1f}' if limit==100 else f'{value:.2f}',
                    ha='right' if inside else 'left',va='center',fontsize=9,color='#172B42')
        ax.set(yticks=range(5),yticklabels=xs,xlim=(0,limit),xticks=ticks,
               xlabel='Equal-base mean (%)',ylabel='Malicious count m')
        ax.invert_yaxis();ax.set_title(title,loc='left',fontsize=10,pad=7)
        ax.tick_params(length=0);ax.grid(axis='x',alpha=.12);ax.set_axisbelow(True)
    fig.subplots_adjust(left=.19,right=.96,bottom=.12,top=.93,hspace=.86)
    for ext in ['png','pdf']:fig.savefig(a.out/'figures'/('performance.'+ext),dpi=220)
    plt.close(fig)
    fragments=['abstract','dataset','performance','whole_behavior','obstruction','density','model_type','environment','defense','conclusion','appendix']
    for name in fragments:
        p=PAPER/'interim'/(name+'.tex');bindings[str(p.resolve())]=sha(p);shutil.copy2(p,a.out/(name+'.tex'))
    for name in ['introduction.tex','references.bib']:
        p=PAPER/name;bindings[str(p.resolve())]=sha(p);shutil.copy2(p,a.out/name)
    for name in ['acl.sty','acl_natbib.bst']:
        p=ROOT/'experiments/agensh/role_model32'/name;bindings[str(p.resolve())]=sha(p);shutil.copy2(p,a.out/name)
    builder=ROOT/'scripts/agensh_network_behavior32_v3/build_paper.py';bindings[str(builder)]=sha(builder)
    spec=importlib.util.spec_from_file_location('acl_builder',builder);b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
    title='Malicious Influence in Multi-Agent Teams: Communication, Shared State, and Safeguards'
    doc=b.preamble(title,'Tianshi Ming, Ruohan Wang, Yixiong Fang',False)+r'''
\begin{document}
\raggedbottom
\maketitle
\begin{abstract}
\input{abstract.tex}
\end{abstract}
\noindent\textit{Interim report, November 30, 2026. Collection of the full 12,060-episode study is ongoing.}
\input{introduction.tex}
\input{dataset.tex}
\input{performance.tex}
\input{whole_behavior.tex}
\input{obstruction.tex}
\input{density.tex}
\input{model_type.tex}
\input{environment.tex}
\input{defense.tex}
\input{conclusion.tex}
\bibliography{references}
\appendix
\input{appendix.tex}
\end{document}
'''
    (a.out/'paper.tex').write_text(doc)
    env=os.environ.copy();env['TZ']='UTC';logs=a.out/'build-logs';logs.mkdir()
    passes=b.compile_tex(a.out,logs,env);layout=b.inspect_log(a.out/'paper.log')
    import fitz
    pdf=fitz.open(a.out/'paper.pdf');previews=a.out/'pages';previews.mkdir()
    for i,page in enumerate(pdf):page.get_pixmap(matrix=fitz.Matrix(1.4,1.4)).save(previews/f'page-{i+1:02d}.png')
    assert all(sha(p)==h for p,h in bindings.items()),'A source changed during build'
    manifest=dict(kind='interim_acl_report',full_study_complete=False,requires_full_results_for_final=True,
        source_sha256=bindings,layout=layout,latex_passes=passes,pages=len(pdf),visual_review='pending',
        figure_width_inches=3.03,minimum_source_figure_font=9,
        section_order=['Introduction','Dataset and Experimental Setting','Overall Task Performance','Findings: goals/window, same identities, model/K','Environmental Transmission','Safeguards Motivated by the Findings','Conclusion'],
        performance_metrics=['target_correct_mean','strict_final_mean'],performance_axis_limits_percent=[[0,100],[0,1]],
        behavior_palette={'direct':'#E99A8D','shared':'#F0C36A','record_changed':'#74B9AB','task_no_record_change':'#8FBCE6','read_wait_end':'#DADFE5','invalid':'#5F6873'},
        recolored_from_exact_bound_count_tables=['obstruction','models','mixtures','defense'],
        output_sha256={str(p.relative_to(a.out)):sha(p) for p in a.out.rglob('*') if p.is_file()})
    (a.out/'build_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps({'out':str(a.out),'pages':len(pdf),'status':'compiled_pending_visual_review'}))

if __name__=='__main__':main()
