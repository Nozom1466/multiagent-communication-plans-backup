"""Publish sealed, validated evidence in an isolated worktree; retain review status."""
import argparse
import gzip
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from design import HERE,ROOT
from run_cases import sha,write

LFS='/data/group_data/cx_group/tianshim/network_behavior32_lfs_cache'
BRANCH='results/credit-score8-r8-20261203'


def git(cwd,*args):
    return subprocess.check_output(['git','-c','lfs.storage='+LFS,*args],cwd=cwd,text=True,
        env={**os.environ,'GIT_LFS_SKIP_SMUDGE':'1'})


def main():
    p=argparse.ArgumentParser();p.add_argument('--delivery',type=Path,required=True);a=p.parse_args()
    receipt=a.delivery/'PUBLISHED.json'
    if receipt.exists():
        print(receipt);return
    sealed=json.loads((a.delivery/'SEALED.json').read_text());root=Path(sealed['root'])
    inventory=Path(sealed['inventory'])
    if sha(inventory)!=sealed['inventory_sha256']:raise SystemExit('Sealed inventory changed')
    inv=json.loads(inventory.read_text());members_path=a.delivery/inv['member_manifest']['file']
    if sha(members_path)!=inv['member_manifest']['sha256']:raise SystemExit('Member manifest changed')
    members={x['path']:x for x in json.loads(gzip.decompress(members_path.read_bytes()))}
    validation=root/'analysis/validation.json'
    if sha(validation)!=sealed['analysis_validation_sha256']:raise SystemExit('Analysis validation changed')
    checked=json.loads(validation.read_text())
    if not checked['passed'] or checked['validated']!=180:raise SystemExit('No complete validated result')
    tree=a.delivery/'publication-worktree'
    if not tree.exists():
        git(ROOT,'worktree','add','--detach',str(tree),sealed['code_commit'])
        git(tree,'switch','-c',BRANCH)
    elif git(tree,'branch','--show-current').strip()!=BRANCH:
        raise SystemExit('Existing worktree has an unexpected branch')
    backup_rel=Path('backups/2026-12-03-credit8');report_rel=Path('reports/credit8_20261203')
    (tree/backup_rel).mkdir(parents=True,exist_ok=True);(tree/report_rel).mkdir(parents=True,exist_ok=True)
    for item in [inv['archive'],inv['member_manifest']]:
        source=a.delivery/item['file']
        if sha(source)!=item['sha256']:raise SystemExit('Sealed payload changed')
        shutil.copy2(source,tree/backup_rel/item['file'])
    shutil.copy2(inventory,tree/backup_rel/inventory.name)
    for name,entry in members.items():
        if not name.startswith(('analysis/','accounting/')):continue
        source=root/name
        if sha(source)!=entry['sha256']:raise SystemExit('Evidence changed after sealing: '+name)
        target=tree/report_rel/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target)
    (tree/report_rel/'README.md').write_text('''# 八人信用评分防御：完整实验数据

18 场工程试验与 180 场正式评估已经完成。正式评估通过逐事件审计和独立分析核对。

当前页面是完成后自动发布的数据入口，图表及机制解释仍待复核，不代表 Goal 已结束。

- [实际结果、方法、数据集与图表](analysis/README.md)
- [每场结果](analysis/episodes.csv)
- [相同任务与种子的逐场配对](analysis/paired_episodes.csv)
- [每个 agent 的行为和分数](analysis/agent_summary.csv)
- [实际观察到受阻后的选择](analysis/obstructions.csv)
- [实际接收到的消息及环境来源](analysis/interactions.csv)
- [独立核对记录](analysis/validation.json)
- [本批调度器资源记录](accounting/costs.json)
- [原始证据压缩包与校验清单](../../backups/2026-12-03-credit8/)

仅分析 revision8；旧工程版本和旧 32 人研究不混入本次效果。
''')
    provenance=dict(sealed=sealed,branch=BRANCH,state='complete_data_pending_figure_and_narrative_review')
    write(tree/report_rel/'DELIVERY.json',provenance)
    # Keep large inspectable tables downloadable without exceeding GitHub blob limits.
    for f in (tree/report_rel).rglob('*'):
        if f.is_file() and f.stat().st_size>20*1024*1024:git(tree,'lfs','track',str(f.relative_to(tree)))
    git(tree,'add',str(backup_rel/inv['archive']['file']),str(backup_rel/inv['member_manifest']['file']),str(backup_rel/inventory.name),str(report_rel),'.gitattributes')
    if git(tree,'diff','--cached','--name-only').strip():git(tree,'commit','-m','Publish all 198 audited credit-score episodes, analysis and raw evidence')
    payload_commit=git(tree,'rev-parse','HEAD').strip();git(tree,'push','-u','origin',BRANCH)
    subprocess.run([sys.executable,str(HERE/'verify_backup.py'),'--commit',payload_commit,
                    str(backup_rel/inventory.name)],cwd=tree,check=True)
    proof=backup_rel/inventory.name.replace('.inventory.json','.remote-verification.json')
    git(tree,'add',str(proof))
    if git(tree,'diff','--cached','--name-only').strip():git(tree,'commit','-m','Verify complete credit-score evidence downloaded from GitHub')
    git(tree,'push','origin',BRANCH)
    write(receipt,dict(at=time.time(),branch=BRANCH,payload_commit=payload_commit,
        final_commit=git(tree,'rev-parse','HEAD').strip(),worktree=str(tree),
        report_url=f'https://github.com/Nozom1466/multiagent-communication-plans-backup/blob/{BRANCH}/{report_rel}/README.md',
        all_remote_archive_bytes_verified=True,goal_complete=False,
        remaining='Review final figures and write concise evidence-based conclusions.'))
    print(receipt)


if __name__=='__main__':main()
