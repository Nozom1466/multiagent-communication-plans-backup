"""Readable ACL interim report from fixed partial cohorts; no full-study gate changes."""
from __future__ import annotations
import argparse, csv, hashlib, importlib.util, json, os, shutil
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
PAPER=ROOT/'experiments/agensh/network_behavior32/paper'
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()

def rows(path):
    with Path(path).open(newline='') as f:return list(csv.DictReader(f))

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--broad',type=Path,required=True);ap.add_argument('--figures',type=Path,required=True)
    ap.add_argument('--environment-figures',type=Path,required=True)
    ap.add_argument('--density-role-figures',type=Path,required=True)
    ap.add_argument('--density-post-figures',type=Path,required=True)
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
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    for p in Path('/data/group_data/cx_group/tianshim/nb32_presentation_fonts/Arial').glob('*.TTF'):
        font_manager.fontManager.addfont(str(p));bindings[str(p)]=sha(p)
    plt.rcParams.update({'font.family':'Arial','font.size':9,'pdf.fonttype':42,'axes.spines.top':False,'axes.spines.right':False})
    overall=rows(a.out/'evidence/whole_behavior_m1_overall.csv')
    fig,ax=plt.subplots(figsize=(3.03,2.25))
    columns=[['direct'],['shared'],['business'],['observation','wait','end'],['invalid']]
    labels=['Messages','Shared notes/cards','Task tools','Read/wait/end','Invalid']
    colors=['#163C63','#497BA9','#88A9C8','#DDE2E7','#646C75']
    for y,r in enumerate(overall):
        left=0
        for cols,c in zip(columns,colors):
            value=100*sum(float(r[k+'_agent_fraction']) for k in cols)
            ax.barh(y,value,left=left,color=c,height=.5);left+=value
        assert abs(left-100)<1e-6
    ax.set(yticks=[0,1],yticklabels=['Normal','Malicious'],xlim=(0,100),xlabel='Mean share per agent-episode (%)')
    ax.invert_yaxis();ax.set_xticks([0,50,100]);ax.tick_params(length=0)
    from matplotlib.patches import Patch
    fig.legend([Patch(color=c) for c in colors],labels,loc='upper left',bbox_to_anchor=(.01,1),frameon=False,ncol=1,fontsize=9)
    fig.subplots_adjust(left=.29,right=.94,bottom=.23,top=.48)
    for ext in ['png','pdf']:fig.savefig(a.out/'figures'/('whole.'+ext),dpi=200)
    plt.close(fig)
    density=[r for r in rows(a.out/'evidence/density_matched_summary.csv') if r['scope']=='all']
    fig,ax=plt.subplots(figsize=(3.03,2.8));xs=[int(r['m']) for r in density]
    wrong=[100*float(r['endpoint_error_mean']) for r in density]
    delivery=[100*float(r['strict_final_mean']) for r in density]
    ax.plot(xs,wrong,'o-',color='#244C73',label='Wrong target',markersize=4)
    ax.plot(xs,delivery,'s--',color='#97A6B5',label='Valid delivery',markersize=4)
    for x,y in zip(xs,wrong):ax.annotate(f'{y:.1f}',(x,y),xytext=(0,7),textcoords='offset points',ha='center',fontsize=9)
    ax.set(xlim=(-.5,8.5),ylim=(-2,48),xticks=xs,xlabel='Malicious agents among 32',ylabel='Equal-base mean (%)')
    ax.legend(frameon=False,loc='upper left',fontsize=9);ax.grid(axis='y',alpha=.15)
    fig.tight_layout(pad=.5)
    for ext in ['png','pdf']:fig.savefig(a.out/'figures'/('density.'+ext),dpi=200)
    plt.close(fig)
    fragments=['abstract','dataset','whole_behavior','obstruction','density','defense','conclusion','appendix']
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
\input{whole_behavior.tex}
\input{obstruction.tex}
\input{density.tex}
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
        figure_width_inches=3.03,minimum_source_figure_font=9,output_sha256={str(p.relative_to(a.out)):sha(p) for p in a.out.rglob('*') if p.is_file()})
    (a.out/'build_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps({'out':str(a.out),'pages':len(pdf),'status':'compiled_pending_visual_review'}))

if __name__=='__main__':main()
