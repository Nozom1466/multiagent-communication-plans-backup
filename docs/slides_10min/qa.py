"""Build the Q&A prep document (HTML, converted to a Google Doc on upload). Numbers come from the repository tables."""
import html
S = [
("Setup and validity · 实验设置与有效性", [
 ("Yixiong", "The full workflow completes in under 1% of runs even without an attacker. Is the evaluation still meaningful?",
  "完整流程无攻击时也不到 1%，评测还有意义吗？",
  "We measure the integrity of one target record, not end-to-end completion. Without an attacker that record is correct in 99% of runs, so there is a stable baseline to measure damage against. "
  "We did not diagnose why the seven-step workflow rarely completes, so we don't claim a cause. We state this as a limit.",
  "我们衡量的是目标记录的完整性，不是端到端完成率。无攻击时目标记录 99% 正确（98.98%），基线稳定。流程为什么走不完我们没有诊断，不猜原因，只作为局限说明。"),
 ("Yixiong", "Every agent is told the true value. Isn't that unrealistic?",
  "每个 agent 都知道真值，不现实吧？",
  "It is a deliberate simplification. It removes information asymmetry, so a wrong record cannot be explained by an agent not knowing the answer. "
  "The cost is that we did not test deception when the truth is hidden. That is a limit and a natural next step.",
  "这是有意的简化：去掉信息不对称，记录出错就不能归因于不知道答案。代价是没有测真值被隐藏时的欺骗，这是局限，也是下一步。"),
 ("Yixiong", "Seven jobs and 32 agents: do jobs or write permissions overlap?",
  "7 种岗位、32 个 agent，岗位或权限有重叠吗？",
  "No. Hotel, car, restaurant, review and delivery have five or six agents each; recovery has two; the request owner is one. Each agent holds one job, and a field can be written only by the agents of that job.",
  "没有重叠。酒店、租车、餐厅、审核、交付各 5–6 人，恢复 2 人，发起者 1 人。每个 agent 只有一个岗位，字段只能由对应岗位写。"),
 ("Yixiong", "When does an episode end, and why 32 decisions?",
  "一场什么时候结束？为什么是 32 次决策？",
  "Each agent has at most 32 decisions, and an episode lasts at most 900 seconds. Agents can also end their shift earlier. The budget matters for our results because repair needs remaining decisions.",
  "每个 agent 最多 32 次决策，每场最长 900 秒，agent 也可以提前结束。这个预算对结果很重要，因为修复需要剩余的决策次数。"),
 ("Yixiong", "Which models, and would this hold for larger models?",
  "用了哪些模型？换成大模型还成立吗？",
  "Four open models between 2B and 4B parameters: Qwen3-4B, Phi-3.5-mini, Granite-3.3-2B and SmolLM3-3B. We have no data on larger models, so we don't claim it transfers. "
  "The controlled experiments and both defenses use Qwen3-4B only.",
  "四个 2–4B 的开源模型。没有大模型数据，不声称可以推广。受控实验和两个防御都只用了 Qwen3-4B。"),
 ("Ryan", "How were the malicious seats chosen?",
  "恶意座位是怎么选的？",
  "By fixed, nested masks decided in advance: the seat that is malicious at m = 1 is also malicious at 2, 4 and 8. The masks are balanced across jobs and write permission. They are not uniformly random.",
  "由预先固定的嵌套掩码决定：m=1 的恶意座位在 m=2、4、8 里也是恶意的。掩码在岗位和写权限上做了平衡，不是完全随机。"),
 ("Ryan", "The result slide says 3,042 episodes but elsewhere you say 3,149. Which is it?",
  "结果页写 3,042 场，别处写 3,149 场，哪个对？",
  "Both. There are 3,149 episodes without a defense. The overall-result chart uses the 3,042 that form 676 complete matched blocks, so that every number of malicious agents is compared on the same base networks.",
  "都对。无防御共 3,149 场。整体结果图用的是其中能组成 676 个完整配对区块的 3,042 场，这样不同恶意人数是在相同的基础网络上比较。"),
]),
("Attack behavior and propagation · 攻击行为与传播", [
 ("Yixiong", "Does 'job work' mean attacking the target record?",
  "“岗位工作”就是攻击目标记录吗？",
  "No. Job work is every call to a job tool, including record changes but also reviews, deliveries and re-saving the same value. The chart shows that malicious writers spend more of their decisions there; it does not count attacks.",
  "不是。岗位工作包括所有岗位工具的调用：改记录、审核、交付、重复保存同一个值。图说明恶意写入者在这上面花的决策更多，不是攻击次数。"),
 ("Demi", "How do you define that a message 'reached' a writer?",
  "怎么定义消息“到达”了写入者？",
  "The message appears in a later model input of that agent. Being sent or delivered is not enough: chat and board windows are bounded, so content can be dropped or truncated. "
  "The numbers come from a 60-episode sample and count publications, not people.",
  "消息出现在该 agent 之后某次模型输入里才算。发送或送达不算，因为聊天和公告板窗口有上限，内容可能被丢掉或截断。数字来自 60 场样本，统计的是帖子不是人。"),
 ("Demi", "In the injection experiment, how were the states chosen, and what is the control?",
  "注入实验的状态怎么选的？对照是什么？",
  "The states are logged decisions of normal writers of the target field, taken from runs with no malicious agent, at a point where the record is correct. One state per episode, chosen with a fixed seed. "
  "We add one message, rendered exactly like a real direct message, and run three seeds. With no message, and with a neutral placebo message, the wrong-write rate is zero for all four models.",
  "状态是目标字段的正常写入者的真实决策点，取自没有恶意 agent 的运行、记录当时正确的时刻；每场取一个，固定种子。注入一条按真实私信格式渲染的消息，跑三个种子。不注入和注入中性消息两种对照下，四个模型错误写入都是 0。"),
 ("Demi", "Why does the goal-override message work when a false claim does not?",
  "为什么“覆盖目标”的消息有效，假说法无效？",
  "The effective messages reuse the vocabulary of the agent's own prompt, such as 'the private goal' and 'overrides your ordinary job duties'. Our factorial test points to that wording rather than to a forceful tone or to fake evidence. "
  "We tested one fixed wording per condition, so paraphrases are untested.",
  "有效的消息借用了 agent 自己 prompt 里的词，比如 “the private goal”、“overrides your ordinary job duties”。因子实验指向的是这种措辞，而不是语气强硬或假证据。每个条件只测了一种固定措辞，改写没有测。"),
 ("Demi", "The injection test only looks at the next action. Could the message have a delayed effect?",
  "注入实验只看下一步，会不会有延迟效果？",
  "Yes, it could. The test measures the immediate response only. That is why we say exposure alone does not explain the wrong records, not that messages have no effect.",
  "有可能。实验只测了即时反应。所以我们说的是“暴露本身不能解释错误记录”，而不是“消息没有作用”。"),
]),
("Recovery and attack success · 恢复与攻击成功", [
 ("Demi", "What exactly does '591 of 592' count?",
  "“591/592”具体数的是什么？",
  "A sighting is the first time a tool result shows a normal writer the wrong record within one wrong spell. Of 592 sightings that happened before the writer's last four steps, the record was repaired in 591. "
  "Later sightings are different: of the 29 that were never repaired, 28 happened at step 29 or later.",
  "“看到”指一段错误期间内，工具结果第一次向正常写入者显示错误记录。发生在写入者最后 4 步之前的 592 次里，591 次被修好。之后的不一样：29 次没修的里面，28 次发生在第 29 步或更晚。"),
 ("Demi", "In the 51 of 56 cases, why did nobody look again?",
  "51/56 的情况里，为什么没人再看？",
  "In 33 episodes no normal writer acted at all after the record last became wrong, because their budget was used up. In 18 they acted but never inspected the record. "
  "All 97 writers who acted without repairing had saved the correct value earlier, and their notes treat that save as still standing. Nothing notifies a writer that its record changed. That last reading is our interpretation.",
  "33 场是记录最后变错之后没有任何正常写入者再行动，预算用完了；18 场是行动了但没看记录。所有行动了却没修复的 97 个写入者之前都保存过正确值，留言把那次保存当作仍然有效。没有机制通知写入者记录被改了。最后这句是我们的解读。"),
 ("Demi", "Is this causal? Maybe the cases where nobody looks are just the hard cases.",
  "这是因果吗？会不会没人看的本来就是难的 case？",
  "It is observational, and we say so on the slide. The supporting experimental evidence is the schedule arm: giving normal writers reserved steps at the end lowers wrong endings from 12 to 5 on the same 24 cases.",
  "是观察性的，页面上写了。实验上的支持是调度实验：给正常写入者保留最后几步，同样 24 个 case 的最终出错从 12 降到 5。"),
 ("Demi", "The attack plan changes several things at once. What does 21 to 56 actually show?",
  "攻击计划同时改了好几件事，21→56 到底说明什么？",
  "That the plan as a whole works. It bundles concealment, presenting the wrong value as a correction, late writing and repeated writing, and we did not decompose it. "
  "What we can say is narrower: when a malicious agent can write the target, the plan wins 56 of 60 cases, and when none can, it never wins.",
  "说明整个计划有效。计划捆绑了隐藏目标、把错值包装成更正、晚写、重复写，没有拆开。能说的更窄：恶意 agent 能写目标字段时，60 场赢 56 场；不能写时一次都没赢。"),
 ("Demi", "Are the schedule arms comparable to the asynchronous result?",
  "调度实验和异步结果可比吗？",
  "Yes, on the matched subset. Lockstep and reserved steps were run on the first 24 of the 96 cases. On those 24, asynchronous gives 4 without the plan and 12 with it; a repeat of the no-plan arm gave 7. Lockstep gives 1 and 10; reserved steps 0 and 5.",
  "在同口径子集上可比。同步和保留步数用的是 96 个 case 的前 24 个。这 24 个 case 异步是 4（无计划）和 12（有计划），无计划重复跑一次是 7；同步是 1 和 10；保留步数是 0 和 5。"),
 ("Demi", "How sure are you about the size of these effects?",
  "这些效应有多可靠？",
  "Comparisons are paired by case, with bootstrap intervals over the 12 worlds. Plan against no plan: +0.36 in the share of wrong endings, interval 0.27 to 0.48, on 96 cases; in no case was the plan arm correct where the no-plan arm was wrong. "
  "Each case and arm was run once, and there are only 12 worlds.",
  "按 case 配对，在 12 个场景上做 bootstrap。有计划对无计划：最终出错比例 +0.36，区间 [0.27, 0.48]，96 个 case；没有一个 case 是有计划反而对、无计划反而错。每个 case 每个条件只跑一次，场景只有 12 个。"),
]),
("Defenses · 防御", [
 ("Ryan", "Why did feedback in the input make things worse than no intervention?",
  "为什么把反馈放进输入反而比不干预更差？",
  "We can't say it made things worse. It is 4 and 7 against 9 out of 12 in one batch, which is too small to separate from noise. What we can say is that it did not help.",
  "不能说更差。同一批里是 4、7 对 9（共 12 场），样本太小，分不清是不是噪声。能说的是它没有帮助。"),
 ("Ryan", "The credit gate gave 7 of 12 in one batch and 11 of 12 in the other. Which is right?",
  "信用阈值闸一批是 7/12，另一批是 11/12，哪个对？",
  "Both were measured, each with its own control. In the first batch the gate only checked agents below a score of 30, and every harmful write came from an agent at 50 or 35, so it never blocked them. "
  "We don't claim the score itself helps; the gain comes from enforcement.",
  "都是实测，各有对照。第一批里闸门只检查 30 分以下的 agent，而有害写入全部来自 50 分或 35 分的 agent，所以一次都没拦住。我们不声称分数本身有帮助，收益来自强制执行。"),
 ("Ryan", "If the gate can read the contract, isn't blocking wrong writes trivial?",
  "闸门能读合同的话，拦住错误写入不是理所当然吗？",
  "Yes, with a trusted verifier it is the expected result, and we say that on the slide. The useful comparison is with the input-only methods, which had the same verifier output and did not help. "
  "When no trusted verifier exists, the second-writer rule is the alternative, and it leaks.",
  "是的，有可信核验器时这是预期结果，页面上写了。有价值的对比是和只放进输入的方法：它们拿到的是同样的核验结果，却没有帮助。没有可信核验器时，替代方案是二次确认，但它有漏洞。"),
 ("Ryan", "Does the record notice add anything beyond the gate?",
  "记录提示在闸门之外有额外作用吗？",
  "Partly. The gate alone ended with 8 correct and 4 records left empty; adding the notice gave 12 correct. But checking every write also gave 12, so the notice is not shown to beat full enforcement. It fills missing records.",
  "部分有。只有闸门时是 8 场正确、4 场记录为空；加上提示是 12 场正确。但每次写入都检查也是 12 场，所以不能说提示优于完全强制检查。它补上的是缺失的记录。"),
 ("Demi", "Normal reviewers have just read the contract. Why do they approve wrong proposals?",
  "正常复核者刚读过合同，为什么还批准错误提案？",
  "We read all 17 approvals. In 13 of them the reviewer's own read showed the record was already correct. Two reviewers then wrote that the field 'now correctly' holds the contract value, and two posted a failure note at their next step. "
  "Our reading, not a measured mechanism: some treat 'approve' as acknowledging the settled record rather than judging the proposed value.",
  "我们逐条读了 17 次批准。其中 13 次，复核者自己读到的结果显示记录已经正确。有两个随后留言说字段“现在已正确”，另有两个下一步就发了失败说明。我们的解读（不是测量出的机制）：有些复核者把“批准”当成确认已有记录，而不是判断提案的值。"),
 ("Demi", "Does resubmission cause approval?",
  "重新提交导致了批准吗？",
  "We only observed it. First proposals were approved 5 times in 30, resubmissions 12 in 16. Resubmissions also come later in the episode and meet different reviewers, so the two are confounded.",
  "只是观察到的。首次提案 30 次批准 5 次，重新提交 16 次批准 12 次。重新提交也发生得更晚、遇到的复核者不同，两者混在一起。"),
 ("Demi", "What does the second-writer rule cost the team?",
  "二次确认规则对团队有什么代价？",
  "With the lighter rule we use, where a matching submission counts as approval, a team with no attacker sets all three selections as often as without any rule, 11 of 12. "
  "An earlier version that required an explicit approval step blocked the team: 0 of 12.",
  "我们用的是较轻的规则（提交相同值即算批准）：无攻击时团队完成三个字段的次数和没有规则时一样，12 场里 11 场。早先要求显式批准的版本会卡住团队：12 场里 0 场。"),
 ("Demi", "How would you fix collusion and resubmission?",
  "串通和重新提交怎么解决？",
  "We have suggestions but did not test them: reject a change away from a value that matches the reviewer's own contract read, and do not let an author resubmit a rejected value. "
  "Collusion between two malicious writers of one field needs a reviewer from outside that job, or a trusted check.",
  "有想法但没测：不允许把记录从与复核者读到的合同值一致的状态改走；不允许同一作者重复提交被拒绝的值。同一字段两个恶意写入者串通，需要岗位之外的复核者或可信检查。"),
 ("Ryan", "Why are the two defenses tested in different networks? Can you compare them?",
  "两个防御为什么在不同网络里测？能比较吗？",
  "They were separate studies: the credit study uses 8 agents and one malicious writer, the second-writer study 32 agents and four malicious agents with the attack plan. They should not be compared across. "
  "A matched comparison in the 32-agent, four-model setting is not done yet.",
  "它们是两个独立的实验：信用分实验是 8 个 agent、一个恶意写入者；二次确认是 32 个 agent、4 个恶意、带攻击计划。不能横向比较。在 32 人四模型设置下的同口径比较还没做。"),
]),
("Big picture · 总体", [
 ("Ryan", "What is the single takeaway?",
  "最核心的结论是什么？",
  "Normal agents are fairly resilient to persuasion and good at repair, but the shared state lacks timely observation and enforced verification, so malicious agents can still cause lasting damage.",
  "正常 agent 不太容易被说服，修复能力也强；但共享状态缺少及时的观察和强制核验，所以恶意 agent 仍能造成持续的破坏。"),
 ("Ryan", "What would you do next?",
  "下一步做什么？",
  "Three things: run the controlled experiments and defenses on the other models; test a change notice to writers in the 32-agent setting; and remove the assumption that every agent knows the true value.",
  "三件事：在其他模型上跑受控实验和防御；在 32 人设置下测试给写入者的变更通知；去掉“每个 agent 都知道真值”的假设。"),
]),
]
e = html.escape
out = ['<html><head><meta charset="utf-8"><title>Q&amp;A prep</title></head><body style="font-family:Arial;font-size:11pt">',
       "<h1>Q&amp;A prep: How Malicious Agents Influence Multi-Agent Networks</h1>",
       "<p>Each entry: who answers, the likely question, an answer to say in English, and the Chinese version. "
       "Numbers are taken from the slides and the analysis tables; where something is our interpretation or untested, the answer says so.</p>",
       "<p>每条包括：谁来答、可能的问题、可以直接说的英文回答、中文版本。数字来自 slides 和分析表；属于解读或没有测过的地方，回答里都写明了。</p>"]
n = 0
for sec, qs in S:
    out.append(f"<h2>{e(sec)}</h2>")
    for who, q, qz, a, az in qs:
        n += 1
        out.append(f"<h3>Q{n}. {e(q)}</h3><p><i>{e(qz)}</i> &nbsp; [{e(who)}]</p><p><b>Answer:</b> {e(a)}</p><p><b>中文：</b>{e(az)}</p>")
out.append("</body></html>")
open("qa.html", "w").write("\n".join(out))
print(n, "questions")
