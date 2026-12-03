"""Retry only unfinished shards with explicit infrastructure failures; never accepted outcomes."""
import argparse
import fcntl
import json
from pathlib import Path
import re
import subprocess
import time

from design import HERE,ROOT,manifest
from run_cases import sha,write
from cohort import selected_cases


def tick(root,phase='evaluation'):
    submitted=json.loads((root/f'operations/{phase}_submission.json').read_text())
    receipt=root/f'operations/{phase}_recovery_submissions.json'
    history=json.loads(receipt.read_text()) if receipt.exists() else []
    cases=selected_cases(root,phase);blocks=sorted({(c['world'],c['seed']) for c in cases})
    live=set(subprocess.check_output(['squeue','-h','-u','tianshim','-o','%i'],text=True).split())
    remaining=[];reviews=[]
    for original in submitted['jobs']:
        shard=original['shard'];owned=[c for c in cases if blocks.index((c['world'],c['seed']))%submitted['shards']==shard]
        missing=[c for c in owned if not (root/phase/c['id']/'DONE.json').exists()]
        if not missing:continue
        previous=[r for r in history if r['shard']==shard];job=(previous[-1] if previous else original)['job']
        remaining.append(dict(shard=shard,missing=len(missing),job=job))
        if job in live:continue
        state=subprocess.check_output(['sacct','-X','-n','-P','-j',job,'--format=State,ExitCode'],text=True).strip()
        if not state or state.startswith(('RUNNING','PENDING','COMPLETING')):continue
        logs=list((root/'slurm').glob('*-'+job+'.log'))
        log=logs[0] if len(logs)==1 else None;text=log.read_text(errors='replace') if log else ''
        # The job log may point at the interrupted episode's worker log.
        paths=re.findall(r'Episode failed: ([^\n]+/worker\.log)',text)
        for path in paths:
            f=Path(path)
            if f.is_relative_to(root) and f.exists():text+='\n'+f.read_text(errors='replace')
        prohibited=any(x in text for x in ['Audit failed:','Code changed','Code differs','semantic probes failed','DONE checksum mismatch'])
        infrastructure=any(x in text for x in ['socket hang up','ECONNRESET','ECONNREFUSED','ETIMEDOUT','startup exceeded 90s'])
        scheduler_failure=state.startswith(('NODE_FAIL','PREEMPTED','TIMEOUT','BOOT_FAIL'))
        if prohibited or not (infrastructure or scheduler_failure) or len(previous)>=3:
            reviews.append(dict(shard=shard,job=job,state=state,log=str(log),reason='Unrecognized failure, audit/semantic failure, or retry limit; requires inspection'))
            continue
        refreshed=set(subprocess.check_output(['squeue','-h','-u','tianshim','-o','%i'],text=True).split())
        if job in refreshed:continue  # Slurm may have just requeued the original job.
        if phase=='evaluation' and sha(root/'freeze.json')!=submitted['freeze']:raise RuntimeError('Freeze changed; no recovery submission')
        retry=len(previous)+1
        allocation=json.loads((root/'operations/allocation_policy.json').read_text())
        memory_override=root/'operations/host_memory_override.json'
        memory_gib=None
        if memory_override.exists():
            amended=json.loads(memory_override.read_text())
            if amended['model_or_runtime_changed'] or amended['gpu']!=allocation['gpu'] or amended['cpus']!=allocation['cpus_per_job']:
                raise RuntimeError('Host-memory amendment must not change GPU, CPU or model runtime')
            memory_gib=amended['new_memory_gib']
            if memory_gib!=20:raise RuntimeError('Unreviewed host-memory reservation')
        cmd=['sbatch','--parsable',f"--partition={allocation['partition']}",f"--qos={allocation['qos']}",f"--gres=gpu:{allocation['gpu']}:1",
             '--time=04:00:00','--time-min=00:30:00',f'--output={root}/slurm/{phase}-{shard}-retry{retry}-%j.log',
             str(HERE/'slurm_run.sh'),'--out',str(root),'--phase',phase,
             '--shard',str(shard),'--shards',str(submitted['shards'])]
        if phase=='evaluation':cmd+=['--freeze',str(root/'freeze.json')]
        if memory_gib:cmd.insert(2,f'--mem={memory_gib}G')
        newjob=subprocess.check_output(cmd,cwd=ROOT,text=True).strip().split(';')[0]
        record=dict(at=time.time(),shard=shard,retry=retry,previous_job=job,previous_state=state,
            previous_log=str(log),previous_log_sha256=sha(log) if log else None,
            job=newjob,command=cmd,missing_cases=[c['id'] for c in missing],
            reason='Infrastructure-only incomplete attempt; accepted cases remain untouched')
        history.append(record);write(receipt,history);print(json.dumps(record),flush=True)
        if memory_gib:
            memory_cmd=['scontrol','update','JobId='+newjob,f'MemPerTres=gres/gpu:{memory_gib*1024}']
            adjusted=subprocess.run(memory_cmd,capture_output=True,text=True)
            record['memory_override']=dict(command=memory_cmd,returncode=adjusted.returncode,stderr=adjusted.stderr)
            write(receipt,history)
            if adjusted.returncode:raise RuntimeError('Could not apply per-GPU host-memory override to recorded recovery job '+newjob)
    state='all_cases_complete' if not remaining else 'monitoring_with_review_items' if reviews else 'monitoring'
    value=dict(at=time.time(),state=state,remaining=remaining,review_required=reviews,recovery_submissions=len(history))
    write(root/f'operations/{phase}_recovery_status.json',value)
    return not remaining


def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--once',action='store_true');p.add_argument('--phase',choices=['engineering','evaluation'],default='evaluation');a=p.parse_args()
    lock=(a.root/f'operations/.{a.phase}_recovery.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    while True:
        complete=tick(a.root,a.phase)
        if complete or a.once:return
        time.sleep(45)


if __name__=='__main__':main()
