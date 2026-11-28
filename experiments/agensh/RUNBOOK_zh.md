# 在 BABEL 复现受阻协作实验

命令在项目根目录执行。实验的两项外部固定输入是微软 Agensh 提交 `2dae4e14a653da48549fd9aa093f834841475d6c` 和本地 Qwen 权重 `cdbee75f17c01a7cc42f958dc650907174af0554`。软件服务在每个 Slurm 分片启动一次，场景、收件人、权限和历史按团队隔离。计算节点通过回环地址运行所有请求，工人无需云端模型令牌。

## 依赖与启动

本次环境使用 Node 22.23.1、Python 3.12、MySQL Community 8.0.40、Mattermost Team 10.6.0、Agensh 固定版本的 Python 公告板和 TypeScript 路由器。模型由已有 `$HOME/vllm_serve` 环境中的 vLLM 0.19.2rc1.dev109+gaad88f848、Torch 2.11.0+cu128 提供，权重位于标准 Hugging Face 缓存。业务角色通过受控工具调用本场服务。研究用的适配器运行于 Node，分别实现个人任务、模型输入、单动作循环、延迟处理和账本。Agensh 原生监听 WebSocket，去重、持久化、分发消息，并保存和呈现公告。此任务包使用其标准加载器与 prepare/evaluate 钩子；原生进程启动器负责 Slurm 上的服务生命周期。工人不需要编程工作区或代码合并权限。

上游调用约定和权重文件可核对[微软任务包文档](https://github.com/microsoft/Agensh/blob/2dae4e14a653da48549fd9aa093f834841475d6c/agensh/README.md)与[本次 Qwen 权重修订](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507/tree/cdbee75f17c01a7cc42f958dc650907174af0554)。

```bash
bash scripts/agensh/reproduce.sh
sbatch --open-mode=append -o results/agensh/logs/serve-check-%j.log scripts/agensh/probe_gpu.sh
sbatch -A cx -p preempt --qos=preempt_cpu_qos -c 4 --mem=8G -t 00:20:00 \
  -J ag-oracle -o results/agensh/logs/oracle-%j.log \
  --wrap='exec results/agensh/runtime/board-env/bin/python scripts/agensh/study.py oracle'
sbatch --open-mode=append -J ag-pilot -o results/agensh/logs/pilot-%j.log scripts/agensh/worker.sh pilot
```

`reproduce.sh` 会检查两个服务二进制的 SHA-256，按上游 npm 锁文件编译路由器并安装上游公告板的固定依赖。独立权重和 vLLM 路径由 `services.py` 指定。模型由 vLLM 的 `/v1/chat/completions` 提供服务，Mattermost 使用 `/api/v4/posts`、`/api/v4/channels/direct` 与授权 WebSocket；公告板使用 `/board/{id}/note`、`/board/{id}/read`、`/snapshot`。业务服务在每个团队的适配器内处理事务。模型只看到自己的允许工具和该角色可见的业务结果。上游服务器管理身份仅存在于分片进程内存和本地测试数据库。

## 冻结与正式运行

先检查 `results/agensh/oracle` 下 8 场、`pilot-final` 下 4 场的 `DONE.json` 和逐场 `audit.json`。本次基础接口初校另存于 `pilot`。冻结会记录 96 个 case ID、配对条件、上游编译产物散列及研究代码、提示、夹具的散列。一次提交后由 Slurm 分配 8 个独立分片，每卡承接 12 场，每个工人会话与同场其他工人并发。

```bash
results/agensh/runtime/board-env/bin/python scripts/agensh/study.py freeze
sbatch --open-mode=append --array=0-7%8 -o results/agensh/logs/main-%A_%a.log scripts/agensh/worker.sh main
```

这是可重复提交的入口。分片拿到本场文件锁后重新检查完成标记。中断会保留物理尝试目录；恢复时只重开该场并注册新身份，成功场次直接跳过。每一场通过独立审计后，以原子重命名写入 `DONE.json`，其中包含实际采用的尝试名和冻结散列。只重提整个数组或某个分片都使用同一入口。重新采样需要在单独的项目检出和输出目录创建新批次。

## 定位证据

|文件|怎样使用|
|---|---|
|`results/agensh/main/manifest.json`|查某个世界、种子、受阻与网络条件属于哪个分片|
|`main/<场次>/DONE.json`|找该场唯一入选的物理尝试|
|`attempt-*/launch.json`、`fixture.json`|核对作业号、主机、样本、种子及合同|
|`attempt-*/events.jsonl`|按 seq 追踪工具菜单、模型输入、原始输出、动作、服务回执、私信/频道入队与交付|
|`attempt-*/outcome.json`、`audit.json`|核对后台真值、终止原因和独立重算评分|
|`results/agensh/tables/`|下载逐场数据、逐发布与收件人证据、受阻后动作、效应量及调度账目|

单场复核与整批分析命令如下。

```bash
case_dir=results/agensh/main/TR1-w00-s271-h1-l0
attempt_path="$case_dir/$(jq -r .attempt "$case_dir/DONE.json")"
AGENSH_TASK_OUT="$attempt_path" results/agensh/runtime/board-env/bin/python tasks/blocked-team/hooks/evaluate.py
results/agensh/runtime/board-env/bin/python scripts/agensh/analysis.py
```

轨迹中的 `input` 含当时送给模型的个人上下文；`response` 含模型服务原始回答和使用量；`action` 是实际执行或被拒绝的动作。聊天的 `ingress` 表示该收件人的真实路由队列收到了帖子；某次 `input.peers` 才证明帖子进入该收件人随后一次决策。审核最终交付只认服务端的交易真值。提示中的文字声明、发帖成功、工人说“已经完成”均不能直接赢得分数。

## 单独运行回执依赖实验

第二批实验使用第一批的冻结源文件，加一份可审查的补丁。[补充计划](dependency/PLAN_zh.md)

~~~bash
results/agensh/runtime/board-env/bin/python scripts/agensh_dependency/make_variant.py
sbatch -A cx -p preempt --qos=preempt_cpu_qos -c 4 --mem=8G -t 00:20:00 \
  -J ag-dep-check -o results/agensh/dependency/check-%j.log \
  --wrap='exec results/agensh/runtime/board-env/bin/python scripts/agensh_dependency/run.py check'
sbatch -J ag-dep-pilot --open-mode=append -o results/agensh/dependency/pilot-%j.log scripts/agensh_dependency/worker.sh pilot
~~~

完成 12 个工程校验和 4 个模型校准后，固定这一批的样本与版本。每个分片重新登记 18 个独立团队。

~~~bash
results/agensh/runtime/board-env/bin/python scripts/agensh_dependency/run.py freeze
sbatch --array=0-7%8 --open-mode=append -o results/agensh/dependency/array-%A_%a.log scripts/agensh_dependency/worker.sh main
results/agensh/runtime/board-env/bin/python scripts/agensh_dependency/report_dependency.py
~~~

复核已完成的这两批时，可以使用证据包中导出的 Slurm 账单。解包后先运行 `sha256sum -c SHA256SUMS`。依次设置 `AGENSH_SAVED_ACCOUNTING=1` 执行 `scripts/agensh/report.py` 和 `scripts/agensh_dependency/report_dependency.py`，两个脚本都会从原始事件重新算分，只从已保存的 CSV 读取资源账目。最后运行 `scripts/agensh_dependency/overview.py` 生成总览。
