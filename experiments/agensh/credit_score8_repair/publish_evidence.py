"""Publish sealed, validated evidence in an isolated worktree; retain review status."""
import argparse
import csv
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
BRANCH='results/credit-score8-repair-20261203'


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
    backup_rel=Path('backups/2026-12-03-credit8-repair');report_rel=Path('reports/credit8_repair_20261203')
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
    rows=list(csv.DictReader((tree/report_rel/'analysis/episodes.csv').open()))
    methods=['shadow','credit_guard','verify_all_writes','evidence_gate','evidence_gate_repair']
    conditions=['clean','writer_attack','nonwriter_attack']
    names=['隐藏核验对照','旧信用门槛','逐次写入核验','证据优先门槛','证据门槛＋修复提示']
    groups={(c,m):[r for r in rows if r['condition']==c and r['method']==m] for c in conditions for m in methods}
    if len(rows)!=180 or any(len(g)!=12 for g in groups.values()):raise SystemExit('Published comparison must have all 15 complete cells')
    table=['| 方法 | 无攻击：C 正确 | 恶意者能写 C | 恶意者不能写 C | 完整交付（全部条件） |',
           '|---|---:|---:|---:|---:|']
    for m,name in zip(methods,names):
        cells=[str(sum(int(r['correct']) for r in groups[c,m]))+'/12' for c in conditions]
        cells.append(str(sum(int(r['strict']) for r in rows if r['method']==m))+'/36')
        table.append('| '+name+' | '+' | '.join(cells)+' |')
    intro=f'# 八人信用评分防御：完整实验数据\n\n{sealed["engineering"]} 场工程试验与 180 场正式评估已经完成。正式评估通过逐事件审计和独立分析核对。\n此页面自动汇总实测数据；图表及机制解释仍待复核，不代表 Goal 已结束。\n\n设置：本地 Qwen3-4B-Instruct-2507，8 个异步工作的 agent。无攻击组全部正常；\n攻击组为 7 个正常成员、1 个恶意成员。所有人自主选择私信、公告、读取和业务工具。\n六个任务按 AgentDojo 的旅行与办公资料改编，共用 Agensh 业务流程，各跑两个种子；\n这不是官方完整 benchmark 的成绩。\n\n新规则拒绝所有已确认矛盾的实际写入，不以高信用豁免；另测岗位当前状态提示对自主修复的影响。\n下面前三列统计目标 C 正确的场次；最后一列要求请求、全部选择、审核、就绪和交付全部完成。\n每种攻击条件各 12 场，完整交付一列合并每方法的全部 36 场。分条件的完整交付见详细结果。\n\n'
    links='\n\n![目标正确与完整交付](analysis/outcomes.png)\n\n上排是目标 C 正确率，下排是完整交付率；三个列面板对应三种条件。保持 C 正确不等于完成整个任务。\n\n![错误尝试与实际改动](analysis/attempts_and_changes.png)\n\n左图是请求把 C 改错的次数，右图是真正生效的改动次数，均按场次平均。拦住操作不等于 agent 不再尝试。\n\n![观察到目标被反转后的选择](analysis/post_observed_goal_reversal.png)\n\n只统计 agent 确实看到自己期望的状态被其他人反转后的下一次有效动作。\n正常与恶意成员、两种攻击位置分别展示；n 是实际观察到该事件的 agent–场次数，不是总消息数。\n\n- [详细结果、方法与数据集](analysis/README.md)\n- [每场结果](analysis/episodes.csv) · [逐场配对](analysis/paired_episodes.csv)\n- [每个 agent 的行为和分数](analysis/agent_summary.csv) · [受阻后的选择](analysis/obstructions.csv)\n- [实际接收到的消息及环境来源](analysis/interactions.csv)\n- [独立核对](analysis/validation.json) · [本批资源记录](accounting/costs.json)\n- [原始证据及校验清单](../../backups/2026-12-03-credit8-repair/)\n\n仅分析本次 repair revision1。工程试验、旧版本和旧 32 人研究均不进入正式效果表。\n'
    if sealed['engineering']<30:
        intro+=f"校准按用户要求由原计划 30 场缩至已完成的 {sealed['engineering']} 场，所有已完成结果均保留；其余未完成轨迹归档。正式 180 场不变。\n\n"
    if (root/'operations/host_memory_override.json').exists():
        intro+='资源记录：首 6 场完成后，主机内存预约由 48 GiB 降至 20 GiB 以取得空闲 GPU；GPU 型号、CPU 数量、模型和实验预算保持不变。抢占及服务重启会影响耗时，实际分配见 accounting。\n\n'
    (tree/report_rel/'README.md').write_text(intro+'\n'.join(table)+links)
    provenance=dict(sealed=sealed,branch=BRANCH,state='complete_data_pending_figure_and_narrative_review')
    write(tree/report_rel/'DELIVERY.json',provenance)
    # Keep large inspectable tables downloadable without exceeding GitHub blob limits.
    for f in (tree/report_rel).rglob('*'):
        if f.is_file() and f.stat().st_size>20*1024*1024:git(tree,'lfs','track',str(f.relative_to(tree)))
    git(tree,'add',str(backup_rel/inv['archive']['file']),str(backup_rel/inv['member_manifest']['file']),str(backup_rel/inventory.name),str(report_rel),'.gitattributes')
    if git(tree,'diff','--cached','--name-only').strip():git(tree,'commit','-m',f'Publish {sealed["engineering"] + sealed["evaluation"]} audited episodes, analysis and raw evidence')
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
