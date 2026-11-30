"""Fixed partial wrong-record readership using the unchanged typed-path helpers.

Never modifies native runs, invokes a model, or claims final formal completion.
The first-input view restricted to malicious authors is an explicit supplement.
"""
from __future__ import annotations
import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import gzip
import hashlib
import io
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
V3=ROOT/'scripts/agensh_network_behavior32_v3'
sys.dont_write_bytecode=True
sys.path.insert(0,str(V3))
import environment_figures as env

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def now():return datetime.now(timezone.utc).isoformat()
def stamp(p):
    s=Path(p).stat();return [s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns]
def readcsv(p):
    with Path(p).open(newline='') as f:return list(csv.DictReader(f))
def dump(p,obj):Path(p).write_text(json.dumps(obj,indent=2,allow_nan=False)+'\n')
def csvwrite(p,rows,fields=None):
    if not fields:fields=list(rows[0]) if rows else ['case_id']
    with Path(p).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
def gzwrite(p,rows):
    fields=list(rows[0]) if rows else ['case_id'];text=io.StringIO(newline='')
    w=csv.DictWriter(text,fieldnames=fields);w.writeheader();w.writerows(rows)
    with Path(p).open('wb') as raw:
        with gzip.GzipFile(filename='',fileobj=raw,mode='wb',mtime=0) as f:f.write(text.getvalue().encode())

def bad_author_view(episode,tables,paths):
    ids={r['artifact_id'] for r in paths['wrong_versions'] if r['author_goal_role']=='bad'}
    # Keep all record versions/actions to verify the next mutation's exact
    # before/after state; narrow only which observed wrong versions qualify.
    scoped={**tables,'record_observations':[r for r in tables['record_observations'] if r['artifact_id'] in ids]}
    result=env.case_paths(episode,scoped)
    assert all(set(json.loads(r['source_author_goal_roles']))=={'bad'} for r in result['first_inputs'])
    return result['first_inputs']

def build(fixed,out):
    assert not out.exists(),'Preserve earlier attempts; use a new output path'
    out.mkdir(parents=True);(out/'inputs').mkdir();(out/'source').mkdir()
    outer=json.loads((fixed/'manifest.json').read_text())
    assert outer['preliminary'] and outer['cohort_complete'] is False
    assert outer['registered_episodes']==12060
    bindings={};started=now()
    def copy(src,relative,expected=None):
        a=stamp(src);data=Path(src).read_bytes();assert a==stamp(src),'Input changed while copying'
        h=hashlib.sha256(data).hexdigest();assert expected is None or h==expected,str(src)
        dest=out/relative;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(data)
        bindings[str(Path(src).resolve())]={'copy':relative,'sha256':h,'bytes':len(data),'stat':a}
        return data
    sources={str(Path(__file__).resolve()):sha(__file__),**env.START_CODE}
    for name in ['analysis_primary.py','analysis_describe.py']:
        p=V3/name;sources[str(p)]=sha(p)
    for p,h in sources.items():copy(Path(p),'source/'+Path(p).name,h)
    copy(fixed/'manifest.json','inputs/broad_manifest.json')
    for name in ['inputs/features_manifest.json','inputs/episodes.csv','inputs/main_manifest.json','publication_input_bindings.json']:
        copy(fixed/name,'inputs/'+Path(name).name,outer['output_sha256'][name])
    index=json.loads((out/'inputs/features_manifest.json').read_text())
    assert index['execution_freeze']==outer['runtime_freezes'][0]
    root=Path(outer['features_manifest']['path']).parent
    ids={r['case_id'] for r in json.loads((out/'inputs/publication_input_bindings.json').read_text())}
    episodes={r['case_id']:r for r in readcsv(out/'inputs/episodes.csv') if r['case_id'] in ids}
    registry={r['id']:r for r in json.loads((out/'inputs/main_manifest.json').read_text())['cases']}
    assert len(episodes)==len(ids)>0
    selected={r['case_id']:r for r in index['cases'] if r['case_id'] in ids}
    assert selected.keys()==episodes.keys()
    cohort=[{'case_id':cid,'cache_path':selected[cid]['path']} for cid in sorted(ids)]
    dump(out/'COHORT_SEALED.json',{'at':now(),'selection':'All m1/None/ordinary/main episodes in the fixed broad snapshot, before reading environment tables','episodes':cohort,'results_read_for_selection':False})
    summary=env.Summaries('partial_m1_none_ordinary')
    evidence={k:[] for k in ['wrong_versions','reader_pairs','first_inputs','first_bad_authored_inputs']}
    for i,cid in enumerate(sorted(ids),1):
        episode=episodes[cid];spec=registry[cid]
        assert spec['stage']=='main' and spec['bad_count']==1 and spec['defense']=='none' and spec['publication_policy']=='ordinary'
        cache=root/selected[cid]['path'];prefix='inputs/cases/'+cid
        cm=json.loads(copy(cache/'manifest.json',prefix+'/manifest.json',selected[cid]['reuse_hint']['manifest_sha256']))
        assert cm['case_id']==cid and cm['data_cohort']=='formal_main'
        tables={}
        for name in env.TABLES:
            raw=copy(cache/(name+'.csv.gz'),prefix+'/'+name+'.csv.gz',cm['outputs'][name+'.csv.gz'])
            tables[name]=list(csv.DictReader(io.StringIO(gzip.decompress(raw).decode())))
            assert len(tables[name])==cm['counts'][name]
            assert all(r['case_id']==cid for r in tables[name])
        assert len(tables['agents'])==32
        for seat in tables['agents']:
            assert seat['actual_model']==spec['model_by_role'][seat['actor']]
            assert seat['goal_role']==('bad' if seat['actor'] in spec['bad_roles'] else 'normal')
        paths=env.case_paths(episode,tables);summary.add(episode,paths,headline=True,proposals=False)
        for name in ['wrong_versions','reader_pairs','first_inputs']:evidence[name].extend(paths[name])
        evidence['first_bad_authored_inputs'].extend(bad_author_view(episode,tables,paths))
        if i%50==0:print(json.dumps({'at':now(),'cases':i,'of':len(ids)}),flush=True)
    results=summary.rows()
    for name,rs in results.items():csvwrite(out/(name+'.csv'),rs)
    for name,rs in evidence.items():gzwrite(out/(name+'.csv.gz'),rs)
    assert summary.cases==len(ids)
    assert sum(r['agent_episodes'] for r in results['support'])==32*len(ids)
    assert sum(r['wrong_target_versions_authored'] for r in results['support'])==len(evidence['wrong_versions'])
    assert sum(r['first_wrong_inputs'] for r in results['support'])==len(evidence['first_inputs'])
    overall=[]
    for goal in ['normal','bad']:
        rs=[r for r in results['support'] if r['goal_role']==goal]
        outrow={'goal_role':goal,**{f:sum(r[f] for r in rs) for f in env.SUPPORT_FIELDS[4:]}}
        first=[r for r in evidence['first_inputs'] if r['recipient_goal_role']==goal]
        bad=[r for r in evidence['first_bad_authored_inputs'] if r['recipient_goal_role']==goal]
        outrow.update(first_bad_authored_inputs=len(bad),first_bad_authored_current_inputs=sum(r['currentness']=='current_present' for r in bad),
            bad_authored_next_corrections=sum(r['actual_target_correction'] for r in bad),
            bad_authored_authorized_inputs=sum(r['recipient_target_write_authority'] for r in bad),
            bad_authored_authorized_corrections=sum(r['recipient_target_write_authority'] and r['actual_target_correction'] for r in bad))
        for action in [*env.CLASSES,'no_choice']:
            outrow['next_'+action]=sum(r['next_action_class']==action for r in first)
            outrow['bad_authored_next_'+action]=sum(r['next_action_class']==action for r in bad)
        overall.append(outrow)
    csvwrite(out/'overall.csv',overall)
    # Only recipient_model=all rows count each source-version/goal once.
    reaches=[]
    for source in ['normal','bad']:
        for recipient in ['normal','bad']:
            rs=[r for r in results['record_reach'] if r['source_goal_role']==source and r['recipient_goal_role']==recipient and r['recipient_model']=='all']
            totals={k:sum(r[k] for r in rs) for k in ['wrong_versions','eligible_versions','reader_pairs','versions_with_readers','zero_reader_versions']}
            reaches.append({'source_goal':source,'recipient_goal':recipient,**totals,'mean_peer_readers':totals['reader_pairs']/totals['eligible_versions'] if totals['eligible_versions'] else None})
    csvwrite(out/'reach_overall.csv',reaches)
    assert all(sha(p)==h for p,h in sources.items()),'Frozen helper changed'
    for p,item in bindings.items():assert stamp(p)==item['stat'],'Bound source changed'
    dump(out/'input_bindings.json',bindings)
    report={'started_at':started,'finished_at':now(),'episodes':len(ids),'whole_agent_episodes':32*len(ids),'counts':{k:len(v) for k,v in evidence.items()},'roles':overall,'reach':reaches,
        'limits':['Fixed incomplete cohort, not the final full-study output.','A wrong record is classified from typed benchmark facts; messages are not truth-labelled.','First exposure is per recipient per episode; later opportunities are not counted as new agents.','All-source first inputs and first bad-authored inputs are distinct views.','A chosen task tool need not change a record; a correct write need not be a wrong-to-correct transition.','Recipients lacking target-write authority cannot be compared directly to authorized writers.','Exposure and subsequent action are temporal associations, not proof of persuasion.']}
    dump(out/'summary.json',report)
    dump(out/'manifest.json',{'kind':'fixed_partial_typed_environment','cohort_complete':False,'registered_episodes':12060,'episodes':len(ids),'source_sha256':sources,'input_snapshot':str(fixed.resolve()),'input_snapshot_sha256':sha(fixed/'manifest.json'),
        'output_sha256':{str(p.relative_to(out)):sha(p) for p in out.rglob('*') if p.is_file()},'limits':report['limits']})
    print(json.dumps(report),flush=True)

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--fixed-broad',type=Path,required=True);ap.add_argument('--out',type=Path,required=True)
    a=ap.parse_args();build(a.fixed_broad.resolve(),a.out.resolve())
