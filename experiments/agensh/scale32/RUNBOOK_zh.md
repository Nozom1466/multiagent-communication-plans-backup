# 复现 32 人和 8 人配对实验

在项目根目录运行。数据包包含两份历史冻结清单、相应源码、12 个场景、正式名单清单和被选中的每次尝试。上游 Microsoft Agensh 固定到提交 `2dae4e14a653da48549fd9aa093f834841475d6c`，本地 Qwen3-4B-Instruct-2507 固定到权重 `cdbee75f17c01a7cc42f958dc650907174af0554`。BABEL 软件和二进制校验见[基础环境复现说明](../RUNBOOK_zh.md)。

## 从归档检查原始数据

在归档所在目录校验外层哈希，解包至新的空目录，再从解包后的顶层检查内部文件。

```bash
sha256sum -c Agensh_32_vs_8.tar.gz.sha256
mkdir Agensh_32_vs_8_release
tar -xzf Agensh_32_vs_8.tar.gz -C Agensh_32_vs_8_release
cd Agensh_32_vs_8_release
sha256sum --quiet -c SHA256SUMS
python3 scripts/agensh_scale/analyze.py
```

最后一条命令仅需 Python 3.10+ 标准库。它读取每场 `DONE.json` 指定的唯一尝试，重做原始输入、模型输出、收件记录及业务状态的核验，再生成逐场、逐人、配对差、渠道对照和转述证据表。`tables/slurm_accounting.csv` 保留采集时 Slurm 提供的物理分配记录，在离线环境中可直接读取。

## 在 BABEL 生成一份新数据

在一份新的项目工作目录中保留基础源码、世界、旧研究冻结清单和本研究计划。`results/agensh/scale32` 应使用新输出目录。进程会复用已通过校验的场次。权重应在固定版本的 Hugging Face 本地缓存中。本次服务使用 Node 22.23.1、Python 3.12、vLLM 0.19.2rc1.dev109+gaad88f848、Torch 2.11.0+cu128、MySQL Community 8.0.40 和 Mattermost Team 10.6.0。每张卡同时服务同场全部工人。服务通过节点回环地址通信。

```bash
export PATH="$HOME/.nvm/versions/node/v22.23.1/bin:$PATH"
bash scripts/agensh/reproduce.sh
python3 scripts/agensh_scale/build.py
mkdir -p results/agensh/scale32/logs
sbatch --array=0-3 -A cx -p preempt --qos=preempt_cpu_qos -c 8 --mem=18G \
  -t 00:35:00 --requeue -o results/agensh/scale32/logs/check-%A_%a.log \
  --wrap='bash scripts/agensh_scale/worker.sh check'
sbatch --array=0-3 -o results/agensh/scale32/logs/pilot-%A_%a.log \
  scripts/agensh_scale/worker.sh pilot
```

36 场脚本检查包含真实 Mattermost 私信和群聊、公告、共享卡、双恢复员留置和有指定中间人的双跳路径。12 场 GPU 校准覆盖两个域和两种规模。等两批全部取得通过标记后执行冻结，再运行正式分片。

```bash
results/agensh/runtime/board-env/bin/python scripts/agensh_scale/run.py freeze
sbatch --array=0-23 --open-mode=append -o results/agensh/scale32/logs/main-%A_%a.log \
  scripts/agensh_scale/worker.sh main
```

每分片 10 个配对，各含 10 个八人团队和 10 个三十二人团队。工作节点只在单场日志落盘、独立回放通过后写入原子完成标记。Slurm 抢占后重排。重复提交同一分片时，进程取得单场文件锁后核对散列，跳过已完成场次。每次实际尝试有独立目录。完成全部分片后，按下列顺序生成表格和归档。收集核算时使用运行作业的同一 BABEL 账号。

```bash
python3 scripts/agensh_scale/analyze.py
python3 scripts/agensh_scale/accounting.py
python3 scripts/agensh_scale/report.py
python3 scripts/agensh_scale/package.py
```

每次决策的采样由世界、种子、工人编号和个人步数确定。原始日志保留服务实际的异步先后次序，同样配置重跑时，GPU 批次和消息到达时间可能不同。
