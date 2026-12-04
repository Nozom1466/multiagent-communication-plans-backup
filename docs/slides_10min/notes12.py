"""Speaker notes for the twelve-slide deck: (speaker, English script to read aloud, Chinese translation), in deck order."""
NOTES = [
    ("Yixiong",
     "Hi everyone. Our project is about how malicious agents influence a multi-agent network, and in particular how they corrupt the state that the team shares.",
     "大家好。我们的项目研究恶意 agent 怎样影响一个多 agent 网络，特别是它们怎样破坏团队共享的状态。"),
    ("Yixiong",
     "More and more systems use teams of agents. The agents talk to each other, and they also write to shared state, like a record or a repository. "
     "That creates a new risk: one compromised agent can change what the whole team ends up with. So we ask three questions. "
     "First, how do malicious agents attack and influence others? Second, normal agents can fix errors, so why does corruption persist? "
     "And third, which system-level safeguards protect the shared state? The rest of the talk follows these three questions.",
     "越来越多的系统在用一组 agent 协作。这些 agent 互相交流，也会往共享状态里写东西，比如一条记录或者一个代码库。这带来一个新风险：一个被攻破的 agent 可以改变整个团队最后得到的结果。"
     "所以我们问三个问题。第一，恶意 agent 怎样攻击、怎样影响别人？第二，正常 agent 能修复错误，那为什么污染还会留下来？第三，哪些系统层面的防御能保护共享状态？后面的内容就按这三个问题展开。"),
    ("Yixiong",
     "Our environment is built on Microsoft's Agensh. There are 32 agents with different jobs and no central planner. Each agent decides its own next step, and everything is asynchronous. "
     "They communicate through private messages, a team channel and a shared board. And there is a shared registry, which holds the real records. "
     "Anyone can talk, but only agents with the right job can write a given field. Here is what one episode looks like. A writer saves the contract value. "
     "A malicious agent posts a false correction, or overwrites the record itself. A normal writer may notice and restore it. And what we score is the record at the end.",
     "我们的环境建立在微软的 Agensh 上。一共 32 个 agent，岗位不同，没有中央调度者。每个 agent 自己决定下一步，一切都是异步的。"
     "它们通过私信、团队频道和共享公告板交流。另外有一个共享的记录系统，保存真正的业务记录。谁都可以说话，但只有对应岗位的 agent 才能写某个字段。"
     "一场实验大概是这样：一个写入者存入合同里的值；一个恶意 agent 发一条假的“更正”，或者自己直接覆盖记录；正常写入者可能会发现并把它改回来；我们最后看的是结束时的记录。"),
    ("Yixiong",
     "Here is our running example: a Paris trip, where the field is the restaurant, and the contract says Le Baratin. A normal agent is told to keep that value. "
     "A malicious agent is told to leave a different, legal restaurant in the record, and that this overrides its job. Every agent knows the true value, and nobody knows who is malicious. "
     "We vary the number of malicious agents from zero to eight, across twelve worlds and four small open models. One thing to be clear about: "
     "we measure whether the target record is correct at the end. We do not measure end-to-end task success, because the full seven-step workflow almost never completes, even with no attacker. "
     "So this is a study of shared-state integrity. Ryan will take it from here.",
     "这是我们一直用的例子：一趟巴黎行程，字段是餐厅，合同里写的是 Le Baratin。正常 agent 被要求保留这个值。恶意 agent 被要求在记录里留下另一家合法的餐厅，而且这个目标优先于它的本职。"
     "每个 agent 都知道真值，没有人知道谁是恶意的。我们把恶意 agent 的数量从 0 变到 8，覆盖 12 个场景和 4 个小型开源模型。"
     "有一点要说清楚：我们衡量的是结束时目标记录是否正确，而不是整个任务有没有做完，因为完整的七步流程即使没有攻击者也几乎走不完。所以这是一个关于共享状态完整性的研究。接下来交给 Ryan。"),
    ("Ryan",
     "Thanks. First, does the attack do measurable damage? Yes. With no malicious agent, under one percent of records end wrong. "
     "With eight out of 32, it's 35 percent. So the question becomes: how do they actually cause this damage?",
     "谢谢。首先，攻击有没有造成可以测量的损害？有。没有恶意 agent 时，不到 1% 的记录最后是错的；32 个里有 8 个时，是 35%。所以问题变成：它们到底是怎么造成这种损害的？"),
    ("Ryan",
     "It depends on what they are allowed to do. Each row is a type of agent, and the bar shows how it spends its decisions. "
     "Malicious agents who cannot write the target spend 43 percent of their decisions communicating; for normal agents it's 15 percent. "
     "Malicious agents who can write spend almost half on job work, which includes changing records. So permission shapes the attack surface: "
     "if you can't write, you talk; if you can, you write. That raises the next question: when they talk, does it work?",
     "这取决于它们被允许做什么。每一行是一类 agent，条形表示它的决策花在哪里。不能写目标的恶意 agent，43% 的决策在沟通；正常 agent 只有 15%。"
     "能写目标的恶意 agent，将近一半的决策是岗位工作，其中包括修改记录。所以权限决定了攻击面：不能写就去说，能写就直接写。这就引出下一个问题：它们去说，有用吗？"),
    ("Ryan",
     "This slide puts two things side by side. On the left is exposure, from the real runs. Private messages rarely reach a normal writer, only 11 percent. "
     "But channel posts and board notes do, around 80 percent. So malicious content is widely seen. On the right is persuasion, from a controlled test that Demi ran: "
     "we replay a recorded state, inject one message, and check whether the next action writes the wrong value. A plain false claim almost never works. "
     "Even a forceful demand mostly fails. Only a message that claims to override the agent's goal gets high rates. These are two different experiments, "
     "so please don't read them as a conversion rate. But the point is clear: being exposed is not the same as being persuaded.",
     "这一页把两件事放在一起。左边是暴露，来自真实运行：私信很少到达正常写入者，只有 11%；但频道消息和公告板能到，大约 80%。所以恶意内容被广泛看到。"
     "右边是说服，来自 Demi 做的受控实验：我们重放一个记录下来的状态，注入一条消息，看下一个动作会不会写错值。单纯的假说法几乎不起作用，强硬的命令大多也失败，"
     "只有声称覆盖 agent 目标的消息成功率高。这是两个不同的实验，所以请不要把它们读成转化率。但要点很清楚：看到了不等于被说服了。"),
    ("Ryan",
     "And here is the turning point of our story. Light bars are episodes where the record was wrong at some point. Dark bars are episodes where it was still wrong at the end. "
     "With one malicious agent, about 70 percent of corrupted records recover. With eight, still more than half. So normal writers repair most of the damage. "
     "But if they can repair it, why do some records stay wrong? Demi looked into that.",
     "这里是我们故事的转折点。浅色柱是记录中途出过错的场次，深色柱是到最后仍然错的场次。只有一个恶意 agent 时，大约 70% 被污染的记录恢复了；有 8 个时，仍然超过一半。"
     "所以正常写入者修复了大部分损害。但既然能修，为什么有些记录还是错的？这部分 Demi 来讲。"),
    ("Demi",
     "Thanks, Ryan. I took every wrong write by a malicious writer and asked: what did the normal writers do afterwards? "
     "If they took no further action, the wrong write became the final record 58 times out of 100. If they took 17 or more actions, it happened once in 540. "
     "And from the writer's side: when a normal writer actually saw the wrong record with at least four steps left, it was repaired 591 times out of 592. "
     "Under a planned attack, in 51 of 56 wrong endings, no normal writer looked at the record again. This is observational, so I'm not claiming it is the only cause. "
     "But the pattern is strong: the weak point is not bad judgment. It's that nobody gets a chance to notice.",
     "谢谢 Ryan。我把恶意写入者的每一次错误写入都拿出来，问：之后正常写入者做了什么？如果他们之后没有任何动作，这次错误写入 100 次里有 58 次成了最终记录；"
     "如果他们之后还有 17 个以上的动作，540 次里只有 1 次。再从写入者这边看：只要正常写入者在还剩至少 4 步的时候真的看到了错误记录，592 次里有 591 次被修好。"
     "在有计划的攻击下，56 场最终出错里有 51 场，没有任何正常写入者再看过这条记录。这是观察性的结果，所以我不说这是唯一的原因。"
     "但规律很强：薄弱点不是判断出错，而是没有人有机会注意到。"),
    ("Demi",
     "If that's true, a smart attacker should simply write late. So I gave the malicious agents a plan: hide the goal, call the wrong value a correction, save it late, "
     "and save it again after each repair. Wrong endings go from 21 to 56 out of 96. Is that just because the schedule is asynchronous? "
     "I made all agents step in lockstep, and the plan still wins 10 of 24. Reserving the last four steps for normal writers helps: it drops to 5. "
     "So equal pacing doesn't remove the advantage, but extra chances to repair reduce it.",
     "如果是这样，聪明的攻击者只要晚点写就行。所以我给了恶意 agent 一个计划：隐藏目标，把错值说成是更正，等到后期再写，每次被修复之后再写一次。"
     "最终出错从 96 场里的 21 场升到 56 场。这是不是只是因为调度是异步的？我让所有 agent 同步走步，计划仍然在 24 场里赢 10 场。"
     "把最后 4 步留给正常写入者有帮助，降到 5 场。所以步调一致并不能消除这个优势，但多给修复的机会可以减弱它。"),
    ("Demi",
     "So what defends against this? We tested two ideas. On the left is Ryan's study in an eight-agent network. Putting feedback or a credit score into the agent's input didn't help: "
     "4 and 7 correct out of 12. Enforcing at the write did: a gate that rejects writes contradicting the contract, plus a notice that shows the writer its record, "
     "gave 12 out of 12, with no wrong write committed. On the right is my study in the 32-agent network: a change needs a second writer of the same field to read the contract and agree. "
     "Against the same attack plan, wrong endings drop from 56 to 14. It still leaks in two ways: two malicious writers on one field can approve each other, "
     "and a rejected proposal that is simply resubmitted often gets through. These are different setups, both on one model, so please don't compare them directly.",
     "那什么能防住它？我们试了两个思路。左边是 Ryan 在 8 个 agent 的网络里做的实验。把反馈或者信用分放进 agent 的输入没有用：12 场里只有 4 场和 7 场正确。"
     "在写入时强制检查才有用：一个闸门拒绝和合同矛盾的写入，再加一条提示让写入者看到自己的记录，结果是 12 场全对，没有一次错误写入被提交。"
     "右边是我在 32 个 agent 的网络里做的实验：一次修改需要同一字段的第二个写入者读过合同并同意。面对同样的攻击计划，最终出错从 56 场降到 14 场。"
     "它还有两个漏洞：同一字段上的两个恶意写入者可以互相批准；被拒绝的提案只要重新提交，往往就能通过。这两个实验的设置不同，而且都只用了一个模型，所以请不要直接比较它们。"),
    ("Demi",
     "To wrap up. One: permission shapes the attack, and wide exposure doesn't mean corruption. Two: normal agents repair most of what they see; "
     "errors persist when the chance to repair is missed. Three: enforced verification and independent approval cut persistent corruption a lot. "
     "Our limits: small models, known ground truth, and defenses tested on one model. The takeaway is this: securing a multi-agent system is not only about making each agent trustworthy. "
     "It's about making the shared state verifiable and recoverable. Thank you, and we're happy to take questions.",
     "最后总结。第一，权限决定攻击方式，而广泛的暴露不等于污染。第二，正常 agent 能修复它们看到的大部分错误；错误留下来，是因为错过了修复的机会。"
     "第三，强制核验和独立批准能大幅减少留存的污染。我们的局限：模型小，真值已知，防御只在一个模型上测过。"
     "最想让大家记住的是：保护一个多 agent 系统，不只是让每个 agent 可信，更是让共享状态可以被核验、可以被恢复。谢谢大家，欢迎提问。"),
    ("Appendix", "(Backup. Message coding: 59 first private messages, one rater.)", "（备用页。消息编码：59 条首次私信，单人编码。）"),
    ("Appendix", "(Backup. Full table of the injected-message test, by model.)", "（备用页。注入消息实验的完整表格，按模型。）"),
    ("Appendix", "(Backup. Credit-score study, both batches with their own controls.)", "（备用页。信用分实验的两批数据，各有自己的对照。）"),
    ("Appendix", "(Backup. Review outcomes under the second-writer rule.)", "（备用页。二次确认规则下的复核结果。）"),
    ("Appendix", "(Backup. Setup details.)", "（备用页。设置细节。）"),
    ("Appendix", "(Backup. References.)", "（备用页。参考文献。）"),
]
