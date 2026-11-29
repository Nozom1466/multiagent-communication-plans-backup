"""ACL two-column build: explicit methods-only check or proof-gated final paper.

This script never writes findings or uploads a document. Final mode needs the
complete scientific figure proof and actual authored result sections.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PAPER=ROOT/'experiments/agensh/network_behavior32/paper'
ACL=ROOT/'experiments/agensh/role_model32'
METHOD_COMPONENTS=('introduction.tex','dataset_setting.tex','appendix_methods.tex','references.bib')
RESULT_COMPONENTS=('abstract.tex','findings.tex','defense.tex','conclusion.tex')
MIN_FINAL_FONT=8.


def require(ok,message):
    if not ok:raise ValueError(message)


def sha(path):
    digest=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):digest.update(block)
    return digest.hexdigest()


def json_read(path):return json.loads(Path(path).read_text())


def tex_escape(text):
    return ''.join({'\\':r'\textbackslash{}','&':r'\&','%':r'\%','$':r'\$','#':r'\#',
                    '_':r'\_','{':r'\{','}':r'\}','~':r'\textasciitilde{}','^':r'\textasciicircum{}'}.get(c,c) for c in text)


def lint_components(paper,final):
    names=list(METHOD_COMPONENTS)+(list(RESULT_COMPONENTS) if final else [])
    if final and (paper/'appendix_results.tex').exists():names.append('appendix_results.tex')
    sources={};texts={}
    for name in names:
        path=paper/name
        require(path.is_file(), 'Required authored paper component missing: '+name)
        content=path.read_text();require(content.strip(),'Empty paper component: '+name)
        sources[str(path.resolve())]=sha(path);texts[name]=content
        if not name.endswith('.tex'):continue
        active=re.sub(r'(?<!\\)%[^\n]*','',content)
        forbidden=(r'\\onecolumn\b',r'\\begin\s*\{(?:figure|table)\*\}',r'\\(?:resizebox|scalebox|tiny)\b',
                   r'\\(?:documentclass|usepackage|geometry)\b',r'\\(?:input|include)\s*\{[^}]*\.\.')
        require(not any(re.search(p,active) for p in forbidden),'Forbidden width/font/layout override in '+name)
        for size in re.findall(r'\\fontsize\s*\{([0-9.]+)\}',active):
            require(float(size)>=MIN_FINAL_FONT,'Font below 8pt in '+name)
        if final:
            require(not re.search(r'\b(?:TODO|TBD|PLACEHOLDER|DUMMY|LOREM IPSUM)\b',active,re.I),'Unfinished marker in '+name)
        if final and name in RESULT_COMPONENTS:
            plain=re.sub(r'\\[A-Za-z]+|[{}]',' ',active)
            require(len(re.findall(r'[A-Za-z]+',plain))>=30,'Result section is not substantive authored text: '+name)
    return names,sources,texts


def figure_proof(root):
    root=Path(root);path=root/'figure_manifest.json';proof=json_read(path)
    require(proof.get('scientific_result') is True and proof.get('engineering_preview') is False,
            'Final paper requires scientific figures, not engineering previews')
    require(proof.get('data_cohort')=='formal_main' and proof.get('completed_episodes')==12060 and proof.get('registered_episodes')==12060,
            'Final paper requires all 12,060 registered formal episodes')
    require(len(proof.get('runtime_freezes',[]))==1,'Final figure proof must bind exactly one runtime freeze')
    sources=proof.get('source_sha256',{});require(sources,'Figure proof lacks input provenance')
    for name,digest in sources.items():
        require(Path(name).is_file() and sha(name)==digest,'Figure analysis source changed: '+name)
    bundles=('behavior_manifest.json','primary_manifest.json','policy_manifest.json','secondary_own_task_manifest.json')
    for name in bundles:
        matches=[Path(p) for p in sources if Path(p).name==name]
        require(len(matches)==1,'Figure proof does not bind one complete '+name)
        meta=json_read(matches[0])
        require(meta.get('cohort_complete') is True and meta.get('completed_episodes')==12060 and meta.get('registered_episodes')==12060,
                'Incomplete analysis bundle for final paper: '+name)
        require(meta.get('output_sha256'),'Analysis bundle lacks CSV output hashes: '+name)
    figures={item['name']:item for item in proof['figures']}
    require(len(figures)==len(proof['figures']),'Duplicate figure identifier')
    for name,item in figures.items():
        require(re.fullmatch(r'[A-Za-z0-9_-]+',name),'Unsafe figure identifier')
        for ext,artifact in item['outputs'].items():
            file=root/artifact['path'];require(file.resolve().parent==root.resolve(),'Unsafe figure artifact path')
            require(sha(file)==artifact['sha256'],'Figure artifact hash mismatch: '+name+'.'+ext)
        require(item.get('min_source_font_points',0)>=9,'Figures need ≥9pt source labels to fit the ACL column: '+name)
    required={'action_mix_'+role+'_K'+str(k) for role in ('normal','bad') for k in range(1,5)}
    required|={'defense_target_state_'+c for c in ('core_m0','core_m1','stress_m8')}
    required|={'defense_delivery_'+c for c in ('core_m0','core_m1','stress_m8')}
    require(required<=set(figures),'Required goal/model/K or matched defense figures missing')
    return proof,figures


def final_content_gate(texts,figures):
    combined='\n'.join(v for k,v in texts.items() if k.endswith('.tex'))
    references=set(re.findall(r'\\paperfigure\s*\{([^}]+)\}',combined))
    require(references<=set(figures),'Paper refers to an unverified figure: '+repr(sorted(references-set(figures))))
    all_behavior={'action_mix_'+role+'_K'+str(k) for role in ('normal','bad') for k in range(1,5)}
    require(all_behavior<=references,'Final text/appendix must include both goal classes across all four K/model panels')
    require(re.search(r'\\defensetable\s*\{core_m1\}',texts['defense.tex']),
            'Defense section must include the matched core_m1 outcome table via \\defensetable{core_m1}')
    # Direct graphics are disallowed: the macro pins every panel to verified proof.
    require(not re.search(r'\\includegraphics\b',combined),'Use \\paperfigure for source-bound plots')
    return references


def read_csv(path):
    with Path(path).open(newline='') as f:return list(csv.DictReader(f))


def defense_table(root,cohort):
    states=read_csv(Path(root)/('defense_target_state_'+cohort+'.csv'))
    deliveries={r['method']:r for r in read_csv(Path(root)/('defense_delivery_'+cohort+'.csv'))}
    require(len(states)==len(deliveries)==4,'Matched defense table needs four policies')
    lines=[r'\begin{tabular}{@{}lrrrr@{}}',r'\toprule',r'Policy & Correct & Wrong & Missing & Deliver \\',r'\midrule']
    for r in states:
        d=deliveries[r['method']]
        for field in ('cohort','mask_index','registered_units','estimable_units','registered_bases','estimable_bases'):
            require(r[field]==d[field],'Defense table support mismatch: '+field)
        values=[float(r[k+'_mean']) for k in ('target_correct','endpoint_error','endpoint_missing')]
        require(abs(sum(values)-1)<1e-7,'Defense target-state partition invalid')
        values.append(float(d['mean']))
        lines.append(tex_escape(r['method'].capitalize())+' & '+' & '.join(f'{v*100:.1f}' for v in values)+r' \\')
    lines.extend((r'\bottomrule',r'\end{tabular}'))
    return '\n'.join(lines)+'\n'


def preamble(title,author,engineering):
    extra=r'''
\usepackage{eso-pic}
\AddToShipoutPictureBG{\AtPageCenter{\makebox(0,0){\rotatebox{45}{\textcolor[gray]{0.90}{\fontsize{27}{31}\selectfont METHODS ONLY -- NO RESULTS}}}}}
''' if engineering else ''
    return r'''\documentclass[11pt]{article}
\usepackage[preprint]{acl}
\usepackage{times,latexsym}
\usepackage[T1]{fontenc}
\usepackage[utf8]{inputenc}
\usepackage{microtype,graphicx,booktabs,tabularx}
\setlength{\emergencystretch}{1em}
\let\aclthebibliography\thebibliography
\renewcommand{\thebibliography}[1]{\aclthebibliography{#1}\raggedright}
\makeatletter\setlength{\@fptop}{0pt}\makeatother
\newcommand{\paperfigure}[3]{\begin{figure}[tb]\centering\includegraphics[width=\columnwidth]{figures/#1.pdf}\caption{#2}\label{#3}\end{figure}}
\newcommand{\defensetable}[3]{\begin{table}[tb]\centering\small\input{generated/defense_#1.tex}\caption{#2}\label{#3}\end{table}}
\AtBeginDocument{\typeout{LAYOUT-COLUMN-WIDTH=\the\columnwidth}\typeout{LAYOUT-TEXT-WIDTH=\the\textwidth}\typeout{LAYOUT-TEXT-HEIGHT=\the\textheight}}
'''+extra+'\n\\hypersetup{pdftitle={'+tex_escape(title)+'},pdfauthor={'+tex_escape(author)+'}}\n'+\
        '\\title{'+tex_escape(title)+'}\n\\author{'+tex_escape(author)+'}\n'


def document(title,author,engineering,appendix_results):
    text=preamble(title,author,engineering)+r'''
\begin{document}
\raggedbottom
\maketitle
'''
    if engineering:
        text+=r'''\noindent\textbf{Internal layout check only.}
This document checks the ACL two-column layout of the introduction, dataset,
methods, and references. It contains no experimental findings and is not a
completed research report. Registered counts describe the design only.
\input{introduction.tex}
\input{dataset_setting.tex}
\appendix
\input{appendix_methods.tex}
\bibliography{references}
'''
    else:
        text+=r'''\begin{abstract}
\input{abstract.tex}
\end{abstract}
\input{introduction.tex}
\input{dataset_setting.tex}
\input{findings.tex}
\input{defense.tex}
\input{conclusion.tex}
\bibliography{references}
\appendix
\input{appendix_methods.tex}
'''
        if appendix_results:text+='\\input{appendix_results.tex}\n'
    return text+'\\end{document}\n'


def run(command,cwd,log,env=None):
    process=subprocess.run(command,cwd=cwd,env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    Path(log).write_text(process.stdout)
    require(process.returncode==0,'Build command failed; see '+str(log))
    return process.stdout


def inspect_log(path):
    text=Path(path).read_text(errors='replace')
    overfull=[dict(axis=a,points=float(v),context=tail.strip()) for a,v,tail in re.findall(r'Overfull \\([hv])box \(([0-9.]+)pt too (?:wide|high)\)([^\n]*)',text)]
    unresolved=[line for line in text.splitlines() if 'undefined' in line.lower() or 'Rerun to get cross-references right' in line]
    metrics={key:float(value) for key,value in re.findall(r'LAYOUT-([A-Z-]+)=([0-9.]+)pt',text)}
    require('COLUMN-WIDTH' in metrics and 'TEXT-WIDTH' in metrics,'Missing actual TeX geometry proof')
    require(2*metrics['COLUMN-WIDTH']<metrics['TEXT-WIDTH'],'Document is not two-column')
    require(not overfull,'Overfull boxes must be fixed before delivery: '+repr(overfull))
    require(not unresolved,'Unresolved references/citations: '+repr(unresolved))
    return dict(overfull_boxes=overfull,unresolved_references=unresolved,geometry_tex_points=metrics,
                column_width_inches=metrics['COLUMN-WIDTH']/72.27)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode',choices=('methods-layout','final'),required=True)
    parser.add_argument('--paper',type=Path,default=PAPER)
    parser.add_argument('--figures',type=Path)
    parser.add_argument('--title')
    parser.add_argument('--author')
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();final=args.mode=='final';out=args.out.resolve()
    require(not out.exists(),'Use a new build directory; old build evidence is preserved')
    names,sources,texts=lint_components(args.paper,final)
    proof=None;figures={};used=set()
    if final:
        require(args.figures is not None and args.title and args.author,'Final mode requires verified figures and explicit title/author')
        proof,figures=figure_proof(args.figures);used=final_content_gate(texts,figures)
        sources[str((args.figures/'figure_manifest.json').resolve())]=sha(args.figures/'figure_manifest.json')
        title,author=args.title,args.author
    else:title,author='Methods-Only Layout Check: 32-Agent Network Study','Internal engineering document -- no research results'
    require(shutil.which('pdflatex') and shutil.which('bibtex') and shutil.which('gs'),'Local pdflatex, bibtex and Ghostscript required')
    out.mkdir(parents=True)
    for name in names:
        shutil.copyfile(args.paper/name,out/name)
        require(sha(out/name)==sources[str((args.paper/name).resolve())],'Paper component changed during build: '+name)
    for name in ('acl.sty','acl_natbib.bst'):
        sources[str((ACL/name).resolve())]=sha(ACL/name);shutil.copyfile(ACL/name,out/name)
    if final:
        (out/'figures').mkdir();(out/'generated').mkdir()
        for name in used:shutil.copyfile(args.figures/figures[name]['outputs']['pdf']['path'],out/'figures'/(name+'.pdf'))
        for cohort in ('core_m0','core_m1','stress_m8'):(out/'generated'/('defense_'+cohort+'.tex')).write_text(defense_table(args.figures,cohort))
    (out/'paper.tex').write_text(document(title,author,not final,'appendix_results.tex' in texts))
    env=os.environ.copy();env['SOURCE_DATE_EPOCH']='1795906800';env['TZ']='UTC';env['FORCE_SOURCE_DATE']='1'
    logs=out/'build-logs';logs.mkdir()
    command=['pdflatex','-interaction=nonstopmode','-halt-on-error','-file-line-error','-no-shell-escape','paper.tex']
    run(command,out,logs/'latex-1.txt',env)
    run(['bibtex','paper'],out,logs/'bibtex.txt',env)
    run(command,out,logs/'latex-2.txt',env);run(command,out,logs/'latex-3.txt',env)
    layout=inspect_log(out/'paper.log')
    if final:
        for name in used:
            item=figures[name];scale=layout['column_width_inches']/item['width_inches']
            require(item['min_source_font_points']*scale>=MIN_FINAL_FONT,'Figure label shrinks below 8pt: '+name)
    pages=out/'page-previews';pages.mkdir()
    run(['gs','-q','-dSAFER','-dBATCH','-dNOPAUSE','-sDEVICE=png16m','-r120','-sOutputFile='+str(pages/'page-%03d.png'),str(out/'paper.pdf')],
        out,logs/'render.txt',env)
    run(['gs','-q','-dSAFER','-dBATCH','-dNOPAUSE','-sDEVICE=txtwrite','-sOutputFile='+str(out/'paper-extracted.txt'),str(out/'paper.pdf')],
        out,logs/'text-extraction.txt',env)
    images=sorted(pages.glob('*.png'));require(images,'No rendered PDF pages')
    from PIL import Image
    sizes={p.name:list(Image.open(p).size) for p in images}
    require(all(w<h for w,h in sizes.values()),'Unexpected nonportrait page')
    sources[str(Path(__file__).resolve())]=sha(__file__)
    artifact=dict(schema_version=1,mode=args.mode,scientific_report=final,
        status='compiled_pending_visual_review',publication_authorized=False,
        source_sha256=sources,figure_manifest_sha256=sha(args.figures/'figure_manifest.json') if final else None,
        source_runtime_freezes=proof['runtime_freezes'] if final else [],used_figures=sorted(used),
        page_count=len(images),page_sizes_pixels=sizes,layout=layout,
        tool_versions={tool:subprocess.check_output([tool,'--version'],text=True).splitlines()[0] for tool in ('pdflatex','bibtex','gs')},
        python_version=sys.version,source_date_epoch=env['SOURCE_DATE_EPOCH'],
        outputs={str(p.relative_to(out)):sha(p) for p in out.rglob('*') if p.is_file()},
        limitations=['Compilation is not visual acceptance; inspect all page PNGs.',
            'Methods-layout mode has no findings, abstract results, or completed-report claim.',
            'This command never uploads or publishes a document.'])
    (out/'build_manifest.json').write_text(json.dumps(artifact,indent=2)+'\n')
    print(json.dumps(dict(out=str(out),mode=args.mode,pages=len(images),status=artifact['status'],column_inches=layout['column_width_inches'])))


if __name__=='__main__':main()
