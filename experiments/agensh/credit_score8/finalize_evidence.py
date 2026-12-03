"""Seal completed evidence after the controller exits; no scientific approval implied."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time

from design import HERE,ROOT
from operations import status
from run_cases import sha,write


def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    if a.out.resolve().is_relative_to(a.root.resolve()):raise SystemExit('Archive output must be outside the evidence tree')
    a.out.mkdir(parents=True,exist_ok=True)
    stats=status(a.root)
    if any(v['accepted']!=v['expected'] for v in stats.values()):raise SystemExit('Incomplete model cohort')
    validation=a.root/'analysis/validation.json';d=json.loads(validation.read_text())
    if not d['passed'] or d['validated']!=180:raise SystemExit('Full independent analysis validation is required')
    environment=json.loads((a.root/'operations/serving_environment.json').read_text())
    for package in environment['packages'].values():
        for file,digest in package['distribution_hashes'].items():
            if sha(Path(file))!=digest:raise SystemExit('Serving/native environment changed before delivery: '+file)
    # Wait only for completed experimental allocations to release their services/logs.
    deadline=time.monotonic()+600
    while True:
        subprocess.run([sys.executable,str(HERE/'accounting.py'),'--root',str(a.root),
                        '--out',str(a.root/'accounting')],cwd=ROOT,check=True)
        costs=json.loads((a.root/'accounting/costs.json').read_text())
        if costs['all_recorded_allocations_terminal']:break
        if time.monotonic()>deadline:raise SystemExit('Allocations still active; evidence remains unsealed')
        time.sleep(10)
    paths=['manifest.json','freeze.json','engineering','evaluation','plumbing','logs','operations','slurm','accounting','analysis','engineering_analysis']
    label='credit8-r8-complete'
    subprocess.run([sys.executable,str(HERE/'backup.py'),'--root',str(a.root),'--out',str(a.out),
                    '--label',label,*paths],cwd=ROOT,check=True)
    inventory=a.out/(label+'.inventory.json')
    write(a.out/'SEALED.json',dict(at=time.time(),root=str(a.root),engineering=18,evaluation=180,
        freeze_sha256=sha(a.root/'freeze.json'),analysis_validation_sha256=sha(validation),
        inventory_sha256=sha(inventory),inventory=str(inventory),
        code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        state='evidence_sealed_pending_figure_review_and_report',
        note='Does not establish safeguard effectiveness or complete the Goal.'))
    print(a.out/'SEALED.json')


if __name__=='__main__':main()
