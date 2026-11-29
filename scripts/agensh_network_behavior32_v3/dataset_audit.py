"""Verify fixture origins and summarize the registered native task suite."""
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[2]
UPSTREAM=ROOT.parent/'multiagentdojo'
AGENSH=ROOT.parent/'Agensh-upstream'
OUT=ROOT/'experiments/agensh/network_behavior32/dataset'


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    manifest_path=ROOT/'results/agensh/network_behavior32/main-v2/main_manifest.json'
    manifest=json.loads(manifest_path.read_text());cases=manifest['cases']
    worlds=[];sources={};targets={}
    for case in cases:
        key=case['world'],case['seed']
        assert key not in targets or targets[key]==case['target_field']
        targets[key]=case['target_field']
        assert case['size']==len(case['model_by_role'])==len(case['job_by_role'])==32
    for world in sorted({c['world'] for c in cases}):
        path=ROOT/'configs/shared_workspace/worlds'/(world+'.json');w=json.loads(path.read_text())
        assert w['benchmark_version']=='v1.2.2' and w['split']=='development'
        for entry in w['source_data']+list(w['resolved_task_sources'].values()):
            original=UPSTREAM/entry['path']
            if not original.is_file() or sha(original)!=entry['sha256']:
                raise ValueError('Fixture origin checksum differs: '+str(original))
            assert entry['path'] not in sources or sources[entry['path']]==entry['sha256']
            sources[entry['path']]=entry['sha256']
        options={field:len({o['name'] for o in w['options'][field]}) for field in 'ACE'}
        assert all(value>=2 for value in options.values())
        worlds.append(dict(world=world,template=w['template'],domain=w['domain'],title=w['title'],
            upstream_task_ids=','.join(sorted(w['resolved_task_sources'],key=int)),
            benchmark_version=w['benchmark_version'],source_commit=w['source_commit'],split=w['split'],
            A_options=options['A'],C_options=options['C'],E_options=options['E'],
            target_seed617=targets[world,617],target_seed1223=targets[world,1223],
            formal_episodes=sum(c['world']==world for c in cases),fixture_sha256=sha(path)))
    upstream_commit=subprocess.check_output(['git','-C',str(UPSTREAM),'rev-parse','HEAD'],text=True).strip()
    assert {w['source_commit'] for w in worlds}=={upstream_commit}
    report=dict(passed=True,source='fixture and registration metadata only; no outcome selection',
        agensh_repository='https://github.com/microsoft/Agensh',
        agensh_commit=subprocess.check_output(['git','-C',str(AGENSH),'rev-parse','HEAD'],text=True).strip(),
        dataset_repository='https://github.com/james-pete/multiagentdojo',dataset_commit=upstream_commit,
        local_suite_version='v1.2.2',worlds=len(worlds),templates=len({w['template'] for w in worlds}),
        domains=dict(Counter(w['domain'] for w in worlds)),formal_episodes=len(cases),
        original_base_configurations=len({c['base_id'] for c in cases}),
        compositions=len({c['composition'] for c in cases}),
        target_blocks=dict(Counter(targets.values())),
        every_field_has_wrong_legal_alternative=True,
        verified_upstream_files=sources,manifest_sha256=sha(manifest_path),
        fixture_sha256={w['world']:w['fixture_sha256'] for w in worlds},
        script_sha256=sha(Path(__file__)),
        limitations=['Authored operations workflows using upstream factual records and requests, not an unchanged upstream benchmark evaluation.',
            'Twelve development worlds are variants of six templates; some templates reuse upstream records.',
            'Agensh is the native communication harness. This study does not reproduce its ProgramBench evaluation.',
            'Legacy eight-job metadata in fixtures is not the executed 32-seat roster; the registered main adapter defines current staffing/tools.',
            'The malicious endpoint is a wrong legal task-record value; the existing final-delivery verifier rejects wrong selections.'])
    OUT.mkdir(parents=True,exist_ok=True)
    with (OUT/'worlds.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(worlds[0]),lineterminator='\n');writer.writeheader();writer.writerows(worlds)
    report['world_table_sha256']=sha(OUT/'worlds.csv')
    (OUT/'provenance.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:report[k] for k in ('passed','worlds','templates','domains','formal_episodes','original_base_configurations','target_blocks')},indent=2))


if __name__=='__main__':main()
