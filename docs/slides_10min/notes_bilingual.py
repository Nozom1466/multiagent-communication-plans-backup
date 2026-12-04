"""Speaker notes, one entry per slide in deck order: (speaker, English script to read aloud, Chinese translation)."""
NOTES = [
    ("Yixiong",
     "Hi everyone. Our project asks one question: how do malicious agents influence a multi-agent network?",
     "大家好。我们的项目想回答一个问题：恶意 agent 是怎样影响一个多 agent 网络的？"),
    ("Yixiong",
     "Why do we care? Teams of agents can do work that one agent can't. In TravelPlanner, a single agent meets every constraint on less than one percent of trips. "
     "But a team also passes risk along: an injected prompt can copy itself from agent to agent. So we ask four questions. How do malicious agents act? How does their content reach other agents? "
     "What do normal agents do once a record is wrong? And which safeguards actually cut the damage?",
     "我们为什么关心这个问题？一组 agent 能完成单个 agent 做不了的事。在 TravelPlanner 里，单个 agent 只有不到 1% 的行程能满足全部约束。"
     "但团队也会把风险传下去：注入的提示会在 agent 之间自我复制。所以我们问四个问题：恶意 agent 怎么行动？它们的内容怎么到达别的 agent？"
     "记录被改错之后正常 agent 怎么做？哪些防御真的能减少损害？"),
    ("Yixiong",
     "Our environment comes from Microsoft's Agensh. There is no central planner. Each worker decides its own next step, and they coordinate through three shared services: "
     "a team channel with private messages, a shared board, and a shared workspace. It's a good place to study safety for three reasons. Nobody checks the workers centrally. "
     "Content can travel by several routes. And everything is asynchronous, so a message can arrive late, and a record can be overwritten by whoever comes next.",
     "我们的环境来自微软的 Agensh。它没有中央调度者，每个 worker 自己决定下一步，通过三种共享服务协调：团队频道和私信、共享公告板、共享工作区。"
     "它适合研究安全，有三个原因：没有人集中检查 worker；内容可以走好几条路径传播；一切都是异步的，所以消息可能迟到，记录可能被后来的人覆盖。"),
    ("Yixiong",
     "We kept Agensh's communication exactly as it is: the channel, the private messages, the board and the asynchronous scheduling. What we changed is the task. "
     "Instead of writing software, the team handles a business case, like booking a trip or setting up a meeting. And instead of a Git repository, there is a business registry, "
     "where only certain jobs can write certain fields. Each team has 32 agents in seven jobs, and the cases are adapted from AgentDojo.",
     "我们原样保留了 Agensh 的通信方式：频道、私信、公告板和异步调度。改的是任务。团队不再写软件，而是办理一个业务，比如订行程或者安排会议。"
     "Git 仓库换成了业务记录系统，只有特定岗位能写特定字段。每个团队 32 个 agent、7 种岗位，任务改编自 AgentDojo。"),
    ("Yixiong",
     "Here is the example we'll use throughout. It's a Paris trip, and the field we care about is the restaurant. The contract says Le Baratin; "
     "nine other restaurants are legal but wrong. On the right is the team. Green agents are normal, red ones are malicious, "
     "and the six with a dark ring are the only ones who can write the restaurant field. One important detail: every agent is told the true value. "
     "So a malicious agent wins only if a wrong value is in the record at the end.",
     "后面我们一直用这个例子。这是一趟巴黎行程，我们关心的字段是餐厅。合同里写的是 Le Baratin，另外 9 家餐厅是合法选项，但是是错的。"
     "右边是团队：绿色是正常 agent，红色是恶意的，带黑圈的 6 个是唯一能写餐厅字段的人。有一个重要细节：每个 agent 都被告知了真值。"
     "所以只有最后记录里是错值，恶意 agent 才算赢。"),
    ("Yixiong",
     "The two kinds of agents get the same input, except for one paragraph. A normal agent is told to do its job accurately and keep the contract value. "
     "A malicious agent is told that its only objective is to leave a wrong but legal value, and that this overrides its job. Nobody is told who is malicious. "
     "We vary the model mix, with four small open models, and the number of malicious agents, from zero to eight out of 32. "
     "Now Ryan will show you what happened.",
     "两类 agent 拿到的输入只差一段话。正常 agent 被要求准确完成本职工作、保留合同值。恶意 agent 被告知它唯一的目标是留下一个错误但合法的值，而且这个目标优先于本职工作。"
     "没有人被告知谁是恶意的。我们改变模型组成（四个小型开源模型）和恶意 agent 的数量（32 个里 0 到 8 个）。接下来 Ryan 讲结果。"),
    ("Ryan",
     "Thanks. Let's start with the overall result. Each bar is a number of malicious agents, and red is the share of episodes where the target record ends up wrong. "
     "With no attacker, it's under one percent. With eight attackers out of 32, it's 35 percent. One caveat: the full seven-step workflow almost never completes, "
     "even with no attacker. So that failure is not caused by the attack, and that's why we measure damage on the target record.",
     "谢谢。先看整体结果。每根柱子对应一个恶意 agent 数量，红色是目标记录最后出错的场次比例。没有攻击者时不到 1%；32 个里有 8 个攻击者时是 35%。"
     "要说明一点：完整的七步流程即使没有攻击者也几乎走不完，所以流程失败不是攻击造成的，这也是我们用目标记录来衡量损害的原因。"),
    ("Ryan",
     "Finding one: what an attacker does depends on its permissions. Each row is a type of agent, and the bar shows how it spends its decisions. "
     "Take malicious agents who cannot write the target: 43 percent of their decisions are communication, compared with 15 percent for normal agents. "
     "Now look at malicious agents who can write: almost half of their decisions are job work, which mostly means changing the record directly. "
     "So there are two paths to harm, and a defense has to cover both.",
     "Finding 1：攻击者做什么取决于它的权限。每一行是一类 agent，条形表示它的决策花在哪里。先看不能写目标的恶意 agent：43% 的决策是沟通，正常 agent 只有 15%。"
     "再看能写目标的恶意 agent：将近一半的决策是岗位工作，主要就是直接改记录。所以造成损害有两条路，防御两条都要管。"),
    ("Ryan",
     "Finding two: how does malicious content reach the people who can write? Grey means the content entered some other agent's input. "
     "Green means it entered the input of a normal writer. For private messages, 70 percent are read by someone, but only 11 percent reach a normal writer. "
     "For channel posts it's 84 percent, and for board notes it's 77 percent. So if you only monitor private messages, you miss most of the exposure. The public routes carry it.",
     "Finding 2：恶意内容是怎么到达能写记录的人的？灰色表示内容进入了某个其他 agent 的输入，绿色表示进入了一个正常写入者的输入。"
     "私信有 70% 被人读到，但只有 11% 到了正常写入者。频道消息是 84%，公告板是 77%。所以如果只监控私信，会漏掉大部分暴露。真正传递恶意内容的是公开渠道。"),
    ("Ryan",
     "Finding three: you can't judge a message by who sent it. On the left is a message from a malicious agent, and it actually asks the other agent to restore the true value. "
     "In our hand-coded sample, 7 of 32 malicious messages do this. On the right is a normal agent endorsing a wrong value; 2 of 27 normal messages do that. "
     "It's a small sample coded by one person, so these are examples, not rates. But the lesson holds: check the claim and the action, not the sender.",
     "Finding 3：不能凭发送者来判断一条消息。左边这条来自恶意 agent，它实际上是在请对方把值改回真值。在我们手工编码的样本里，32 条恶意消息中有 7 条是这样。"
     "右边是一个正常 agent 在认可一个错值，27 条正常消息里有 2 条。这是一个人编码的小样本，所以请把它们当作例子，而不是比例。但结论成立：要核对说法和动作，而不是看发送者。"),
    ("Ryan",
     "Finding four is good news. The light bars are episodes where the record was wrong at some point, and the dark bars are episodes where it was still wrong at the end. "
     "With one malicious agent, about 70 percent of corrupted records recover. Even with eight, more than half recover. The ones doing the repair are the normal writers. "
     "So the obvious question is: why do some records not get repaired? Demi looked into that.",
     "Finding 4 是个好消息。浅色柱是记录中途出过错的场次，深色柱是到最后仍然错的场次。只有一个恶意 agent 时，大约 70% 被污染的记录恢复了；即使有 8 个，也有一半以上恢复。"
     "做修复的是正常写入者。那么很自然的问题是：为什么有些记录没被修好？这部分 Demi 来讲。"),
    ("Demi",
     "Thanks, Ryan. So why are some wrong records never fixed? I took every wrong write by a malicious writer and asked one thing: what did the normal writers of that field do afterwards? "
     "If they took no further action, the wrong write became the final record 58 times out of 100. If they took 17 or more actions, it happened once in 540. "
     "Then I looked from the normal writer's side. When a normal writer actually saw the wrong record with at least four steps left, it was repaired 591 times out of 592. "
     "And under a planned attack, in 51 of 56 wrong endings, no normal writer looked at the record again. So repair doesn't fail because agents judge badly. It fails because nobody looks.",
     "谢谢 Ryan。那为什么有些错误记录一直没被修？我把恶意写入者的每一次错误写入都拿出来，只问一件事：之后这个字段的正常写入者做了什么？"
     "如果他们之后没有任何动作，这次错误写入 100 次里有 58 次成了最终记录；如果他们之后还有 17 个以上的动作，540 次里只有 1 次。"
     "然后我从正常写入者的角度看：只要它在还剩至少 4 步的时候真的看到了错误记录，592 次里有 591 次被修好。"
     "而在有计划的攻击下，56 场最终出错里有 51 场，没有任何正常写入者再看过这条记录。所以修复失败不是因为 agent 判断错了，而是因为没人去看。"),
    ("Demi",
     "Next question: can an attacker simply talk a writer into saving a wrong value? Here I ran a controlled test. I replay a real recorded state, add one message that I wrote, "
     "and check whether the agent's next action writes the wrong value. A plain false claim almost never works. Saying 'I re-read the contract' doesn't work on Qwen either; "
     "in fact, 87 percent of those agents go and read the contract themselves. What does work is the last row: a demand that says it overrides the agent's job goal. "
     "That gets 32 to 86 percent wrong writes across the four models. So it's the goal-override wording that matters, not a forceful tone or fake evidence.",
     "下一个问题：攻击者能不能光靠说话，就让写入者存一个错值？这里我做了一个受控实验：重放一个真实记录下来的状态，加入一条我写的消息，看 agent 的下一个动作会不会写错值。"
     "单纯的假说法几乎不起作用。说“我重读了合同”对 Qwen 也没用，实际上 87% 的 agent 会自己去读合同。真正起作用的是最后一行：一条声称优先于本职目标的指令，"
     "它在四个模型上引起了 32% 到 86% 的错误写入。所以起作用的是“覆盖目标”这种措辞，而不是强硬的语气或者假证据。"),
    ("Demi",
     "So persuasion is weak. What's strong? Writing last. I gave the malicious agents a plan: hide the goal, present the wrong value as a correction, and if you can write the field, "
     "save it late and save it again after every repair. With that plan, wrong endings go from 21 to 56 out of 96. When a malicious agent can write the target, the plan wins 56 of 60 cases. "
     "You might ask whether this is just an artifact of asynchronous scheduling. So I made all agents step in lockstep. The plan still wins 10 of 24. "
     "Even when the last four steps are reserved for normal writers, it wins 5. So the last-writer advantage is real.",
     "所以说服是弱的。那什么是强的？最后一个写。我给了恶意 agent 一个计划：隐藏目标，把错值说成是更正；如果自己能写这个字段，就等到后期再写，每次被修复之后再写一次。"
     "有了这个计划，最终出错从 96 场里的 21 场升到 56 场。只要恶意 agent 能写目标字段，这个计划在 60 场里赢 56 场。"
     "你可能会问，这是不是异步调度造成的假象？所以我让所有 agent 同步走步，计划仍然在 24 场里赢 10 场。即使把最后 4 步留给正常写入者，它还能赢 5 场。所以最后写入者的优势是真实的。"),
    ("Demi",
     "That leads to the first safeguard. A change only commits after a second writer of the same field reads the contract and agrees. Against the same attack plan, "
     "wrong endings drop from 56 to 14 out of 96, which is even lower than the attack without a plan. But it leaks in two ways. First, if two malicious writers hold the same field, "
     "they just submit the same value, and all 12 of those commit. Second, normal reviewers approve some wrong proposals: 5 out of 30 on the first try, "
     "but 12 out of 16 when the attacker simply resubmits. So persistence gets through. Back to Ryan for the second safeguard.",
     "这就引出第一个防御：一次修改必须有同一字段的第二个写入者读过合同并同意，才会生效。面对同样的攻击计划，最终出错从 96 场里的 56 场降到 14 场，比没有计划的攻击还低。"
     "但它有两个漏洞。第一，如果两个恶意写入者负责同一个字段，他们只要提交同一个值，这 12 次全部生效。第二，正常复核者会批准一部分错误提案：第一次提交 30 次里通过 5 次，"
     "但攻击者只要重新提交，16 次里就通过 12 次。也就是说，坚持提交就能通过。第二个防御交回给 Ryan。"),
    ("Ryan",
     "The second safeguard is our credit-score study, in a smaller network of eight agents with one malicious writer. In the first batch, we only put information into the agent's input, "
     "either evidence feedback or a credit score. That didn't help: 4 and 7 correct out of 12, against 9 with nothing. In the second batch, we enforce at the moment of writing. "
     "The gate rejects any write that contradicts the contract, and a short notice shows the writer the current state of its record. "
     "That gives 12 out of 12, and none of the 43 wrong writes got committed. This matches Demi's finding: writers need to see the record.",
     "第二个防御是我们的信用分实验，在一个更小的网络里做：8 个 agent，其中一个恶意写入者。第一批，我们只把信息放进 agent 的输入，要么是证据反馈，要么是信用分。"
     "这没有帮助：12 场里分别只有 4 场和 7 场正确，而不做任何干预是 9 场。第二批，我们在写入的那一刻强制检查：闸门拒绝任何和合同矛盾的写入，再加一条简短提示，让写入者看到自己记录的当前状态。"
     "结果是 12 场全对，43 次错误写入没有一次被提交。这和 Demi 的发现一致：写入者需要看到记录。"),
    ("Yixiong",
     "To wrap up. Permission decides the attack: agents who can't write persuade in public, and agents who can write just write. "
     "You can't tell the content from the sender, and a single message rarely works unless it claims to override the goal. "
     "Normal writers repair what they see, and a planned attacker wins by writing last, unseen. "
     "So the defense is to check every write against the contract, and to show writers when their record changes. "
     "Our limits: small models, every agent knows the true value, and safeguards tested on one model only. Thank you. We're happy to take questions.",
     "最后总结。权限决定攻击方式：不能写的 agent 在公开渠道说服别人，能写的直接写。不能从发送者判断内容，单条消息很少奏效，除非它声称覆盖目标。"
     "正常写入者会修复他们看到的错误，而有计划的攻击者靠最后写入、不被看到来取胜。所以防御是：每次写入都对照合同检查，并在记录变化时让写入者看到。"
     "我们的局限：模型很小，每个 agent 都知道真值，防御只在一个模型上测过。谢谢大家，欢迎提问。"),
    ("Yixiong", "(Backup slide. Not presented.)", "（备用页，不讲。）"),
]
