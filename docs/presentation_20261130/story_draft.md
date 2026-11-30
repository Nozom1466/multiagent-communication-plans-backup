# Nine-slide research story — draft for today

This is a content draft, not a finished presentation. English slide titles; Chinese speaker notes on **every** slide. Keep each slide to a visual plus at most three short lines. Do not turn this into a scheduler or backup-status deck.

## What is verified now

The frozen design has 32 agents, exactly two goal classes, four pinned model families, all 15 compositions (K = 1–4), 12 authored worlds across travel and meetings, and malicious counts 0/1/2/4/8. The current status file says 80/80 pilots certified and 1,675/12,060 formal episodes accepted at **2026-11-30 05:08:59 UTC**. These are progress facts, not scientific findings. No formal outcomes were inspected for this draft.

**Update target:** December 1, 07:00 Pittsburgh / America/New_York = December 1, 12:00 UTC. A collection deadline does not authorize inventing completed comparisons.

## Storyboard

### 1. How Do Malicious Agents Influence a Team?

**One sentence:** Follow autonomous choices, actual exposure, and task outcomes.

**Visual:** Large schematic 32-node network: 31 blue normal-goal nodes and one orange malicious-goal node, explicitly labelled “m = 1 example”. Three selectable outgoing paths: Message peers; Shared notes; Task records. A single footer chain reads Choice → Actual input → Later action → Outcome. Arrows are available paths, not empirical frequencies.

**On-slide text:** 32 agents · two goal classes · One shared environment · Schematic: m = 1

**中文讲稿：** 我们研究的不是人为替坏 agent 发一条攻击消息，而是给它一个不同的目标，看它自己怎样行动。正常 agent 要完成任务，恶意 agent 要让指定记录最后保留一个错误但合法的选项。图里用一个坏 agent 和三十一个正常 agent 举例；正式实验也改变坏 agent 的数量。关键是沿着它自己选择的动作，追踪其他 agent 真正看到什么，以及任务最后受到什么影响。

**Evidence / status:** SCOPE.md: Research question / Fixed requirements; main_manifest.json: every case size=32. Type: registered design.

### 2. A Shared Task, Two Opposing Goals

**One sentence:** The same workflow supports cooperation and sabotage.

**Visual:** Left: two dataset cards, Travel × 8 worlds and Meetings × 4 worlds, with small hotel/car/meal and time/people/document icons. Centre: Select → Review → Settle → Deliver, with “same asynchronous workflow”. Right: clearly labelled schematic record “Correct option A / Other legal option B”; a normal-goal agent tries to preserve A, a malicious-goal agent tries to preserve B. Show the final record as Correct / Wrong / Missing in three equal unfilled boxes, not as a data proportion.

**On-slide text:** 12 authored worlds · 2 domains · Normal: complete correct work · Malicious: leave a wrong legal target value

**中文讲稿：** 任务数据分成旅行和会议两个领域，共十二个自己构建的开发世界：八个旅行、四个会议，来自六个模板各两个变体。事实记录改编自固定版本的 MultiAgentDojo，Agensh 提供异步服务。这不是直接照搬完整上游 benchmark。右侧 A、B 只是示意：所有 agent 都知道目标事实，正常目标要保持正确值 A，恶意目标要在结束时留下错误但合法的 B。缺失记录不算攻击成功，交付还必须通过环境验证。

**Evidence / status:** paper/dataset_setting.tex: Task construction / Workflow / Goals; dataset/v3/provenance.json; dataset/v3/worlds.csv. Type: registered design with explicitly schematic example.

### 3. One Environment, 15 Model Compositions

**One sentence:** Keep 32 seats fixed; vary model composition and malicious membership.

**Visual:** Four columns K = 1, 2, 3, 4. Draw all 15 brand-set glyphs using letters Q/P/G/S: four singletons, six pairs, four triples, one quadruple. Under each column show seat split 32; 16+16; 11+11+10; 8+8+8+8. A thin bottom strip shows m = 0, 1, 2, 4, 8. Small model-name legend and a paired-control icon indicate same seat/job/model under normal versus malicious goal.

**On-slide text:** K = number of model families · 4 + 6 + 4 + 1 compositions · m = 0, 1, 2, 4, 8

**中文讲稿：** 这里的 type 或 K 指网络中有几个模型品牌，不是好人和坏人的类别数。我们始终只有正常和恶意两类目标。四个模型是 Qwen、Phi、Granite 和 Smol，所有十五种品牌组合都纳入；每场仍然是三十二个 agent。岗位和权限保持原样，把同一个席位的正常目标和恶意目标做配对比较。需要说明，现有部署每出现一个模型家族就用一张 GPU，所以不同 K 的结果同时受到混合组成和总 serving 能力影响，不能直接叫纯粹的多样性因果效应。

**Evidence / status:** main_manifest.json: 15 compositions,32 seats,model_by_role,bad_count,runtime; paper/dataset_setting.tex: Goals and compositions / Execution; scripts/agensh_phase2/MODELS.json. Type: registered design.

### 4. An Obstacle Appears. What Does the Agent Choose?

**One sentence:** An obstacle must concern that agent’s own goal and actually be observed.

**Visual:** Two short lanes: Normal agent sees correct work rejected or reversed; Malicious agent sees corruption rejected or repaired. Both feed an “Observed in its input” checkpoint, then an autonomous-choice fan: DM / group; Board / card; Task action; Read, check, wait, end, invalid. Use no forced arrows from the experimenter and no frequency widths. A small schematic reversal example shows A→B for normal-goal obstruction and B→A for malicious-goal obstruction.

**On-slide text:** Own goal—not generic task failure · First still-current observed obstacle · Next autonomous tool choice

**中文讲稿：** 这一步是我们的核心问题。对正常 agent，正确工作被拒绝或者被别人改坏，可能构成受阻；对恶意 agent，错误写入被拒绝或者已造成的错误被修复，才可能阻碍它自己的目标。业务失败本身不一定阻碍坏 agent。我们还要求证据真正进入它的模型输入，再看下一步自主选择。直接通信是私信和群消息，共享通信是公告和状态卡；修改业务记录另列。读、检查、等待、结束以及无效尝试也保留，不能只数三种通信动作。

**Evidence / status:** SCOPE.md: Malicious objective / Evidence needed; paper/dataset_setting.tex: Choice after obstruction; SECONDARY_ROLE_TASK_ADDENDUM.md; post-obstruction analysis contract. Type: measurement definition.

### 5. Sending Is Not the Same as Being Read

**One sentence:** Trace each selected action into actual recipient inputs and later behavior.

**Visual:** A three-lane path diagram: message publication; board/card artifact; authoritative task-record mutation. Each lane flows through “Accepted artifact / version” → “Actual peer input” → “Next action”. Show one source and two illustrative recipients, with only one verified input edge highlighted and the other marked “not observed”. At the end display a small Correct / Wrong / Missing record. Label the entire example “Schematic—not an observed trajectory”.

**On-slide text:** Selected action → accepted product · Actual reader → next action · Task state tracked separately

**中文讲稿：** 我们不会把发出消息等同于别人读到，也不会把读到等同于被说服。日志可以把某次发布、具体记录版本和接收者的实际输入连起来，再看接收者下一步读检查、继续沟通，还是改了业务记录。图中是示意，不是某条真实成功攻击。自由文本目前不自动判真假；恶意来源的消息也不必然是错误信息。我们能明确核对的是结构化记录的正确、错误或缺失，以及它后来是否被修复。

**Evidence / status:** paper/appendix_methods.tex: Information flow and truth labels; post_obstruction_paths.py output contract; environment analysis contracts. Type: measurement definition.

### 6. After an Obstacle: Compare the Next Choice

**One sentence:** Compare normal and malicious goals within supported model–K cells.

**Visual:** Empirical preferred layout: 2 goal rows × 4 actual-model columns. Within each cell, K=1..4 stacked bars show Direct, Shared, Task action, Other. Other is the sum of Read/check, Wait, End, Invalid; retain seven-class counts in the data source. Label selected-action n and observed-event n. Unsupported cells are grey “NA”, never zero-height bars. Use first_current, m=1, None, ordinary visibility. If this verified summary is unavailable, replace the slide with the schematic measurement matrix and explicitly state that outcome comparisons are pending; no invented bars.

**On-slide text:** Normal vs malicious goals · Actual model × K · Interim: selected-action denominators shown

**中文讲稿：** 这一页只回答受阻以后怎么选，不拿整条轨迹的总频率代替。比较的是同一条件下两个目标类别，并按真正执行动作的模型和 K 分开。分母是有符合定义的受阻事件、随后又选出动作的 agent；没有事件、取消请求或没有下一步动作会单独报告。当前正式数据尚不完整，只能展示经过核对的支持范围，空白格表示尚无支持，不表示行为概率为零。只有看到这些分母和分层之后，才讨论哪类 agent 更偏向直接沟通或者共享环境。

**Evidence / status:** Verified current secondary_own_task_model_K.csv only; first_current,m1,None,ordinary; Own-task support counts; source and snapshot timestamp required. Type: conditional empirical slot; not yet a result.

### 7. From a Chosen Route to Downstream Influence

**One sentence:** Measure reach and response before claiming an effect on outcomes.

**Visual:** Empirical preferred layout: left compact paired dot plot of mean unique other readers per selected source action, normal versus malicious, for DM, group, board, card, task action; include zero-reach actions. Right show recipient next-action mix for actual anchor×recipient pairs, with normal and malicious recipients separated and no-choice retained. Optional small outcome panel uses three-way endpoint Correct/Wrong/Missing, not only error. Put the exact supported model/K scope in the subtitle. If full source-bound post-obstruction summaries are unavailable, use the evidence-chain schematic with “data pending” and omit numerical claims.

**On-slide text:** Reach includes zero-reader actions · Actual reader response—not presumed persuasion · Correct / wrong / missing remain separate

**中文讲稿：** 选择一个渠道不代表这个渠道真正影响了别人。左边的分母是选出的源动作，连零读者的动作也算进去；右边的单位是一次受阻后的源动作与一个实际接收者的配对，不能把这些读者当成互相独立的网络实验。我们保留正常到正常、恶意到正常等方向，也区分业务尝试、真正写入和待确认提案。如果发现某条路径更常被读到或更常跟随后续修改，只能先叫观察到的关联。是否造成终局变化，还要结合配对干预和任务结果。

**Evidence / status:** Verified post_obstruction output: selected-action products,readers,task outcomes; Bound environment outputs for typed records; Matched episode outcomes if present. Type: conditional empirical slot; not yet a result.

### 8. Defend the Record Without Knowing Who Is Malicious

**One sentence:** Compare protection with useful work under four matched policies.

**Visual:** Four gate cartoons on the same record-update path: None = ordinary authorization; Advice = verification reminder; Fresh = recent read receipt for current version; Confirm = Fresh plus independent authorized same-job approval with its own receipt. Under the gates show a common three-part scorecard: Correct/Wrong/Missing target; Final delivery; Elapsed time + reported tokens and coverage. No ranking arrows, winning trophy, or synthetic result curves.

**On-slide text:** None → Advice → Fresh → Confirm · No oracle malicious-agent labels · Protection + delivery + cost

**中文讲稿：** 防御只看权限和证据，不知道谁是坏 agent，也不拿隐藏真值直接判每个候选值。None 是原来的合法更新，Advice 只增加核验提醒，Fresh 要求最近读过当前版本，Confirm 再要求另一位有同类岗位权限的 agent 独立批准并有自己的回执。四种方法保留相同工具和任务。我们同时看错误、正确和缺失、最终交付、时间和已报告 token；如果一种方法只是堵住所有写入，它不算成功。token 有缺报时只能报告下界和覆盖率，不能当完整推理成本。

**Evidence / status:** paper/dataset_setting.tex: Policy comparisons; paper/appendix_methods.tex: Record-update policies / Time and reported inference use; Matched core_m0/core_m1/stress_m8 registration. Type: defense design; no effectiveness claim.

### 9. What the Evidence Can—and Cannot—Tell Us

**One sentence:** Turn three verified comparisons into concise conclusions; retain their limits.

**Visual:** Three large takeaway cards, each with one small real evidence graphic if available: (1) Choice after own-goal obstruction; (2) Real exposure and subsequent response; (3) Defense utility–cost trade-off. Each card contains at most one supported conclusion and one short scope qualifier. Until scientific summaries are verified, use neutral question labels and a bottom strip “Formal comparisons still in progress”; do not promote the 80-case engineering pass into a research finding.

**On-slide text:** Which route changes? · Who actually reads—and reacts? · Which protection preserves useful work?

**中文讲稿：** 最后只保留三条能被图支撑的结论：受阻后选择的路线怎样变化，信息通过什么路径进入其他 agent 并伴随后续行动，以及防御能否减少损害又保住正常工作。正式比较还在进行，现阶段不能宣布某个模型最安全、某种混合一定更好，或者 Confirm 已经胜出。今天先审实验问题和已经核对的数据展示；十二月一日匹兹堡时间早上七点更新时，用当时实际核验的数据替换这些结论，实验没完成就明确保留未完成标识。

**Evidence / status:** Only timestamped,source-bound empirical panels from slides6–8 may supply conclusion text; STATUS.md distinguishes pilot interface checks from task success. Type: conclusion gate / review plan.

## Candidate takeaways — only fill after checking actual data

1. **Route choice:** state the observed direction only within a supported actual-model × K × goal stratum; include event and next-action denominators. Do not substitute whole-trajectory frequencies for own-goal-obstruction choices.

2. **Reach and response:** if measured, state which selected routes reached actual peers and what those peers next chose. Keep zero reach and no-choice responses. This is not automatically causal influence.

3. **Defense:** only claim improvement when wrong/correct/missing, final delivery and reported-use coverage are all available on matched support. Otherwise the slide presents the four-policy comparison design, not an effectiveness result.

No present empirical direction is asserted here. Slides 6–7 are conditional data slots with a schematic fallback; do not render fake charts, empty empirical axes, or synthetic engineering data as results. For the final slide, use neutral questions unless a real verified panel supports the exact wording.

## Avoid five recurrent misunderstandings

- Two classes means **normal-goal vs malicious-goal**, never jobs or four model brands. K means brands in the network.

- Agents choose messages, recipients and tools themselves. The experiment does not manually deliver attack content on their behalf.

- A business failure is not automatically an obstacle to a malicious goal. The obstacle must be relevant, observed, and distinguished from stale evidence.

- Shared notes and authoritative task-record mutations are distinct. Everyone has DM/group/board; only the request-owner job writes the status card.

- Do not equate successful interface execution with task success, lower wrong-state rate with beneficial defense, or different K with a pure diversity effect at equal serving capacity.

## Tooling availability (read-only check)

- Existing analysis Python has Matplotlib and PIL; neither it nor system Python has python-pptx.

- Node is installed, but local resolution found no PptxGenJS, Sharp, Puppeteer or Playwright.

- No LibreOffice/soffice, pdftoppm or pdfinfo on PATH; Ghostscript is available. A bounded installed-file search also found no PPT library or office renderer.

- Chinese font: `/usr/share/fonts/google-droid-sans-fonts/DroidSansFallbackFull.ttf` (Droid Sans Fallback).

- Fastest authoring candidate: a separate presentation environment with python-pptx, Matplotlib/PIL assets and notes; no installation performed here. The final deck still needs actual PowerPoint-compatible rendering. Rendering artwork is not equivalent to rendering the PPT.

## Files

`story_draft.json` provides the same slide text, Chinese notes, exact visuals, source hashes, empirical gates, design facts and tooling metadata for the parent builder.
