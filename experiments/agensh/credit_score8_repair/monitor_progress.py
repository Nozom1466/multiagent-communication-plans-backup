"""Read-only progress monitoring; output stays outside the sealed evidence tree."""
import argparse
from collections import Counter
from datetime import datetime
import fcntl
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import time

from run_cases import write
from design import ROOT

BRANCH='progress/credit-score8-repair-20261203'
RELATIVE=Path('reports/credit8_repair_live')


def publish(out):
    """Publish only progress in a dedicated branch, preserving research outputs."""
    tree=out/'publication-worktree'
    env={**os.environ,'GIT_LFS_SKIP_SMUDGE':'1'}
    def git(cwd,*args):
        return subprocess.check_output(['git','-c','lfs.storage=/data/group_data/cx_group/tianshim/network_behavior32_lfs_cache',*args],
                                       cwd=cwd,env=env,text=True,stderr=subprocess.STDOUT)
    if not tree.exists():git(ROOT,'worktree','add','-b',BRANCH,str(tree),'HEAD')
    if git(tree,'branch','--show-current').strip()!=BRANCH:raise RuntimeError('Unexpected progress worktree branch')
    target=tree/RELATIVE;target.mkdir(parents=True,exist_ok=True)
    for name in ['README.md','latest.json']:shutil.copy2(out/name,target/name)
    git(tree,'add',str(RELATIVE))
    if git(tree,'diff','--cached','--name-only').strip():git(tree,'commit','-m','Update audited safeguard evaluation progress')
    git(tree,'push','-u','origin',BRANCH)
    write(out/'publication.json',dict(at=time.time(),commit=git(tree,'rev-parse','HEAD').strip(),
        url=f'https://github.com/Nozom1466/multiagent-communication-plans-backup/blob/{BRANCH}/{RELATIVE}/README.md'))


def snapshot(root):
    receipt=json.loads((root/'operations/evaluation_submission.json').read_text())
    jobs=[j['job'] for j in receipt['jobs']]
    recovery=root/'operations/evaluation_recovery_submissions.json'
    if recovery.exists():jobs += [j['job'] for j in json.loads(recovery.read_text())]
    result=subprocess.run(['squeue','-h','-j',','.join(jobs),'-o','%i|%T|%M|%R'],capture_output=True,text=True)
    states=[]
    for line in result.stdout.splitlines():
        job,state,elapsed,reason=line.split('|',3)
        states.append(dict(job=job,state=state,elapsed=elapsed,reason=reason))
    completed=[]
    for marker in (root/'evaluation').glob('*/DONE.json'):
        d=json.loads(marker.read_text());completed.append(dict(case=d['case']['id'],accepted_at=d['accepted_at']))
    counts=Counter(s['state'] for s in states)
    controller=json.loads((root/'operations/controller_status.json').read_text())
    recovery_status=json.loads((root/'operations/evaluation_recovery_status.json').read_text())
    return dict(at=time.time(),local_time=datetime.now().astimezone().isoformat(timespec='seconds'),
                accepted=len(completed),expected=180,percent=round(len(completed)/180*100,1),
                job_states=dict(counts),jobs=states,latest_cases=sorted(completed,key=lambda r:r['accepted_at'])[-3:],
                controller=controller['state'],controller_heartbeat_age_seconds=round(time.time()-controller['at']),
                review_required=recovery_status['review_required'],
                recovery_submissions=recovery_status['recovery_submissions'],scheduler_stderr=result.stderr.strip())


def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--hours',type=float,default=6);p.add_argument('--interval',type=float,default=45);p.add_argument('--once',action='store_true')
    p.add_argument('--publish',action='store_true');p.add_argument('--publish-every',type=float,default=300)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    stopping=False
    def stop(signum,frame):
        nonlocal stopping
        stopping=True
    signal.signal(signal.SIGUSR1,stop);signal.signal(signal.SIGTERM,stop)
    lock=(a.out/'.monitor.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    deadline=time.monotonic()+a.hours*3600
    last_publication=0
    while time.monotonic()<deadline and not stopping:
        value=snapshot(a.root);write(a.out/'latest.json',value)
        with (a.out/'history.jsonl').open('a') as f:f.write(json.dumps(value)+'\n')
        status={k:value[k] for k in ['local_time','accepted','expected','percent','job_states','controller','review_required']}
        print(json.dumps(status),flush=True)
        running=value['job_states'].get('RUNNING',0);pending=value['job_states'].get('PENDING',0)
        text=f"# 防御实验进度\n\n更新时间（匹兹堡）：{value['local_time']}\n\n**正式实验已完成并通过审计：{value['accepted']}/180 场（{value['percent']}%）**\n\n"
        text+=f"- GPU 作业正在运行：{running} 个（可能仍在启动服务）。\n- 排队：{pending} 个。\n- 待检查异常：{len(value['review_required'])} 项。\n- 校准：22/22 场已完成，另行计数。\n\n"
        text+=('当前全部等待 GPU，暂时没有可靠的完成时间估计。\n\n' if not running and pending else '')
        text+='每场是一组 8 个 Qwen3-4B agent 从头到尾运行一个任务。正式总数为 6 个任务 × 2 个种子 × 3 种攻击条件 × 5 种方法。\n\n'
        text+='本页每约 5 分钟自动更新；后台每 45 秒检查一次。完成场次已保存，抢占后仅重跑未完成场次。请以页面时间戳判断新鲜度。\n\n'
        text+=f"后台状态：`{value['controller']}`。\n"
        if value['controller_heartbeat_age_seconds']>180 and value['accepted']<180:
            text+=f"\n控制器心跳距今 {value['controller_heartbeat_age_seconds']} 秒，可能正在重新排队或需要检查。\n"
        if value['review_required']:text+='\n待检查详情：\n\n```json\n'+json.dumps(value['review_required'],indent=2,ensure_ascii=False)+'\n```\n'
        (a.out/'README.md').write_text(text)
        done=(a.out.parent/'PUBLISHED.json').exists()
        if done:
            receipt=json.loads((a.out.parent/'PUBLISHED.json').read_text())
            with (a.out/'README.md').open('a') as f:f.write('\n数据及汇总已发布：[查看报告]('+receipt['report_url']+')。图表及结论复核状态见报告。\n')
        if a.publish and (time.monotonic()-last_publication>=a.publish_every or done):
            try:publish(a.out)
            except Exception as error:
                write(a.out/'publication_error.json',dict(at=time.time(),error=repr(error)))
                print('Progress publication failed; local monitoring continues: '+repr(error),flush=True)
            last_publication=time.monotonic()
        if a.once or done:return
        until=time.monotonic()+a.interval
        while time.monotonic()<until and not stopping:time.sleep(min(1,max(0,until-time.monotonic())))
    if stopping:raise SystemExit(75)


if __name__=='__main__':main()
