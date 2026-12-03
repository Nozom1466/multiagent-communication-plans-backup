"""Seal completed evidence after the controller exits; no scientific approval implied."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time

from design import HERE,ROOT
from operations import status
from run_cases import sha,write,inventory


def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    if a.out.resolve().is_relative_to(a.root.resolve()):raise SystemExit('Archive output must be outside the evidence tree')
    a.out.mkdir(parents=True,exist_ok=True)
    stats=status(a.root)
    if any(v['accepted']!=v['expected'] for v in stats.values()):raise SystemExit('Incomplete model cohort')
    validation=a.root/'analysis/validation.json';d=json.loads(validation.read_text())
    if not d['passed'] or d['validated']!=180:raise SystemExit('Full independent analysis validation is required')
    frozen=json.loads((a.root/'freeze.json').read_text())
    environment_path=a.root/'operations/serving_environment.json'
    if sha(environment_path)!=frozen['serving_environment_sha256']:raise SystemExit('Frozen serving inventory changed')
    if inventory()!=frozen['files']:raise SystemExit('Frozen runtime changed before delivery')
    environment=json.loads(environment_path.read_text())
    for package in environment['packages'].values():
        for file,digest in package['distribution_hashes'].items():
            if sha(Path(file))!=digest:raise SystemExit('Serving/native environment changed before delivery: '+file)
    weights=json.loads((a.root/'operations/model_weight_inventory.json').read_text());model=Path(weights['model'])
    if sha(a.root/'operations/model_weight_inventory.json')!=frozen['model_weight_inventory_sha256']:raise SystemExit('Model weight inventory changed')
    if sha(a.root/'operations/allocation_policy.json')!=frozen['allocation_policy_sha256']:raise SystemExit('Allocation policy changed')
    resource_amendments={}
    override=a.root/'operations/host_memory_override.json'
    if override.exists():
        amended=json.loads(override.read_text());policy=json.loads((a.root/'operations/allocation_policy.json').read_text())
        if amended['model_or_runtime_changed'] or amended['gpu']!=policy['gpu'] or amended['cpus']!=policy['cpus_per_job'] or amended['new_memory_gib']!=20:
            raise SystemExit('Unreviewed runtime/resource change')
        for name in ['host_memory_override.json','host_memory_gpu_default_override.json','backfill_window_amendment.json']:
            resource_amendments[name]=sha(a.root/'operations'/name)
    if model.name!=frozen['model_revision']:raise SystemExit('Model revision differs from freeze')
    for name,digest in frozen['model_config'].items():
        if sha(model/name)!=digest:raise SystemExit('Model configuration changed: '+name)
    for item in weights['weights']:
        file=model/item['file']
        if file.stat().st_size!=item['bytes'] or sha(file)!=item['sha256']:raise SystemExit('Model weight changed: '+item['file'])
    write(a.root/'operations/environment_delivery_validation.json',dict(at=time.time(),passed=True,
        environment_sha256=sha(environment_path),runtime_matches_freeze=True,
        resource_amendments=resource_amendments,
        model_revision=model.name,model_weights_rehashed=weights['weights']))
    # Wait only for completed experimental allocations to release their services/logs.
    deadline=time.monotonic()+600
    while True:
        subprocess.run([sys.executable,str(HERE/'accounting.py'),'--root',str(a.root),
                        '--out',str(a.root/'accounting')],cwd=ROOT,check=True)
        costs=json.loads((a.root/'accounting/costs.json').read_text())
        if costs['all_recorded_allocations_terminal']:break
        if time.monotonic()>deadline:raise SystemExit('Allocations still active; evidence remains unsealed')
        time.sleep(10)
    if (a.root/'operations/evaluation_recovery_status.json').exists():
        deadline=time.monotonic()+120
        while json.loads((a.root/'operations/evaluation_recovery_status.json').read_text())['state']!='all_cases_complete':
            if time.monotonic()>deadline:raise SystemExit('Recovery monitor has not closed its logs')
            time.sleep(10)
        time.sleep(2)
    paths=['manifest.json','freeze.json','engineering','evaluation','plumbing','logs','operations','slurm','accounting','analysis','engineering_analysis']
    label='credit8-repair-r1-complete'
    subprocess.run([sys.executable,str(HERE/'backup.py'),'--root',str(a.root),'--out',str(a.out),
                    '--label',label,*paths],cwd=ROOT,check=True)
    inventory_path=a.out/(label+'.inventory.json')
    write(a.out/'SEALED.json',dict(at=time.time(),root=str(a.root),engineering=stats['engineering']['accepted'],evaluation=180,
        freeze_sha256=sha(a.root/'freeze.json'),analysis_validation_sha256=sha(validation),
        inventory_sha256=sha(inventory_path),inventory=str(inventory_path),
        code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        state='evidence_sealed_pending_figure_review_and_report',
        note='Does not establish safeguard effectiveness or complete the Goal.'))
    print(a.out/'SEALED.json')


if __name__=='__main__':main()
