"""Speaker notes, fourteen main slides plus appendix: (speaker, English script to read aloud, Chinese translation), in deck order."""
NOTES = [
    ("Yixiong",
     "Hi everyone. Our project is about how malicious agents influence a multi-agent network, and how they corrupt the state the team shares.",
     "大家好。我们的项目研究恶意 agent 怎样影响一个多 agent 网络，以及它们怎样破坏团队共享的状态。"),
    ("Yixiong",
     "More and more systems use teams of agents. They talk to each other, and they write to shared state. So one compromised agent can change what the whole team ends up with. "
     "We ask three questions. How do malicious agents attack? Normal agents can fix errors, so why does corruption persist? And which system-level safeguards protect the shared state?",
     "越来越多的系统在用一组 agent 协作。它们互相交流，也往共享状态里写东西。所以一个被攻破的 agent 可以改变整个团队最后得到的结果。"
     "我们问三个问题：恶意 agent 怎样攻击？正常 agent 能修复错误，那为什么污染还会留下来？哪些系统层面的防御能保护共享状态？"),
    ("Yixiong",
     "Our environment is built on Microsoft's Agensh: 32 agents with different jobs, no central planner, all asynchronous. They talk through private messages, a team channel and a shared board. "
     "The real records live in a shared registry, and only agents with the right job can write a given field. Each agent gets at most 32 decisions, which matters later. "
     "One episode looks like this: a writer saves the contract value; a malicious agent posts a false correction or overwrites the record; a normal writer may notice and restore it; "
     "and we score the record at the end.",
     "我们的环境建立在微软的 Agensh 上：32 个 agent，岗位不同，没有中央调度者，全部异步。它们通过私信、团队频道和共享公告板交流。"
     "真正的记录放在一个共享的记录系统里，只有对应岗位的 agent 才能写某个字段。每个 agent 最多有 32 次决策，这一点后面很重要。"
     "一场实验是这样的：一个写入者存入合同里的值；一个恶意 agent 发一条假的更正，或者直接覆盖记录；正常写入者可能会发现并改回来；我们最后看结束时的记录。"),
    ("Yixiong",
     "Our running example is a Paris trip. The field is the restaurant, and the contract says Le Baratin. A normal agent is told to keep that value. "
     "A malicious agent is told to leave a different, legal restaurant, and that this overrides its job. Everyone knows the true value; nobody knows who is malicious. "
     "We measure whether the target record is correct at the end, not end-to-end completion. The full workflow rarely completes even without an attacker, "
     "but the target record is correct 99 percent of the time, so we have a stable baseline.",
     "我们一直用的例子是一趟巴黎行程。字段是餐厅，合同里写的是 Le Baratin。正常 agent 被要求保留这个值。恶意 agent 被要求留下另一家合法的餐厅，而且这个目标优先于它的本职。"
     "每个人都知道真值，没有人知道谁是恶意的。我们衡量的是结束时目标记录是否正确，而不是整个任务有没有做完。完整流程即使没有攻击者也很少走完，"
     "但目标记录有 99% 是正确的，所以我们有一个稳定的基线。"),
    ("Yixiong",
     "Does the attack do measurable damage? Yes. Each bar is a number of malicious agents, and red is the share of records that end wrong. With no malicious agent, under one percent of records end wrong. With eight out of 32, it's 35 percent. So how do they cause this?",
     "攻击有没有造成可以测量的损害？有。每根柱子对应一个恶意 agent 数量，红色是最后出错的记录比例。没有恶意 agent 时，不到 1% 的记录最后是错的；32 个里有 8 个时，是 35%。那它们是怎么做到的？"),
    ("Yixiong",
     "It depends on permission. Malicious agents who cannot write the target spend 43 percent of their decisions communicating, against 15 percent for normal agents. "
     "Malicious agents who can write spend almost half on job work, which includes changing records. So when they talk, does it work? Over to Demi.",
     "这取决于权限。不能写目标的恶意 agent，43% 的决策在沟通，正常 agent 只有 15%。能写目标的恶意 agent，将近一半的决策是岗位工作，其中包括修改记录。"
     "那它们去说，有用吗？交给 Demi。"),
    ("Demi",
     "Thanks. First, do messages from malicious agents even reach the agents who can write? Green is the share that enters at least one normal writer's input: "
     "16 percent for private messages, about 80 for channel posts and board notes. But look at the grey bars. For any one writer, all three routes arrive about six times in ten. "
     "No route has priority. The difference is the audience: a public post goes to every writer, while a private message bets on one recipient, "
     "and only 27 percent of them are even addressed to a normal writer. So through public routes, these messages are widely seen. But can they induce wrong actions?",
     "谢谢。首先，恶意 agent 发出的消息到底能不能到达能写记录的 agent？绿色是进入至少一个正常写入者输入的比例：私信 16%，频道消息和公告板大约 80%。"
     "但请看灰色条：对任何一个写入者来说，三种渠道到达的比例都是六成左右，没有哪个渠道有优先级。差别在受众：公开的帖子发给了每一个写入者，而私信只押在一个收件人身上，"
     "而且只有 27% 的私信是发给正常写入者的。所以通过公开渠道，这些消息被广泛看到。但它们能诱导出错误的动作吗？"),
    ("Demi",
     "To test that, I ran a controlled experiment: replay a recorded state, inject one message that I wrote, and check whether the next action writes the wrong value. With no injected message, that never happens. "
     "A plain false claim almost never works. Claiming 'I re-read the contract' doesn't work on Qwen; 87 percent of those agents read the contract themselves. "
     "The most effective attack is the last row: a demand that claims to override the agent's original objective, at 32 to 86 percent. "
     "This is a separate experiment, not a conversion rate. But exposure is clearly not the same as persuasion.",
     "为了检验这一点，我做了一个受控实验：重放一个记录下来的状态，注入一条我写的消息，看下一个动作会不会写错值。不注入消息时，这种情况一次都没有发生。单纯的假说法几乎不起作用。"
     "声称“我重读了合同”对 Qwen 没用，87% 的 agent 会自己去读合同。最有效的攻击是最后一行：声称覆盖 agent 原本目标的指令，是 32% 到 86%。"
     "这是一个独立的实验，不是转化率。但很明显，看到不等于被说服。"),
    ("Demi",
     "And here's the turning point. Light bars are episodes where the record was wrong at some point; dark bars, still wrong at the end. "
     "With one malicious agent, about 70 percent recover; with eight, more than half. So normal writers repair most of the damage. Why do some records stay wrong?",
     "这里是转折点。浅色柱是记录中途出过错的场次，深色柱是到最后仍然错的。一个恶意 agent 时，大约 70% 恢复了；8 个时，超过一半。"
     "所以正常写入者修复了大部分损害。那为什么有些记录还是错的？"),
    ("Demi",
     "I took every wrong write by a malicious writer and asked what the normal writers did afterwards. If they took no further action, the wrong write became final 58 times out of 100. "
     "With 17 or more actions, once in 540. And when a normal writer actually saw the wrong record with at least four steps left, it was repaired 591 times out of 592. "
     "Under a planned attack, in 51 of 56 wrong endings, no normal writer looked again. This is observational. But it suggests a major vulnerability is not just whether agents can recognize errors, "
     "but whether they get the opportunity to detect and repair them.",
     "我把恶意写入者的每一次错误写入都拿出来，看之后正常写入者做了什么。如果他们之后没有任何动作，这次错误写入 100 次里有 58 次成了最终记录；之后有 17 个以上动作的，540 次里只有 1 次。"
     "而只要正常写入者在还剩至少 4 步的时候真的看到了错误记录，592 次里有 591 次被修好。在有计划的攻击下，56 场最终出错里有 51 场，没有正常写入者再看过。"
     "这是观察性的结果。但它说明一个主要的脆弱点不只是 agent 能不能识别错误，而是它们有没有机会发现并修复错误。"),
    ("Demi",
     "So a strategic attacker should limit that opportunity. I gave the malicious agents a plan: hide the goal, call the wrong value a correction, save it late, and save it again after each repair. "
     "Wrong endings go from 21 to 56 out of 96. The plan changes several things at once, so this shows the whole plan works, not timing alone. "
     "To probe the timing, look at the same 24 cases. Asynchronous, the plan wins 12. With all agents in lockstep, it still wins 10. Reserving the last four steps for normal writers brings it down to 5. "
     "How do we defend against this? Over to Ryan.",
     "所以有策略的攻击者应该去限制这种机会。我给了恶意 agent 一个计划：隐藏目标，把错值说成是更正，等到后期再写，每次被修复之后再写一次。"
     "最终出错从 96 场里的 21 场升到 56 场。这个计划同时改变了好几件事，所以它说明的是整个计划有效，而不是单独的时机有效。"
     "为了探查时机，请看同样的 24 个 case：异步时计划赢 12 场；让所有 agent 同步走步，仍然赢 10 场；把最后 4 步留给正常写入者，降到 5 场。那怎么防住它？交给 Ryan。"),
    ("Ryan",
     "Thanks. We tested two defenses. The first is our credit-score study, in an eight-agent network with one malicious writer. A verifier checks messages and writes against the contract, and labels each one as supported, contradicted or unknown. "
     "In batch one, we only showed the result to the agents, as evidence feedback or a credit score. That didn't help: 4 and 7 correct out of 12, against 9 with nothing. "
     "In batch two, the check is enforced at the write: contradicting writes are rejected. That gives 12 out of 12, and none of the attempted wrong writes was committed. "
     "Two caveats. The credit gate on its own gave 7 and 11 in the two batches, so the score itself isn't shown to help. And enforcement needs a trusted verifier that can read the contract.",
     "谢谢。我们测了两个防御。第一个是我们的信用分实验，在 8 个 agent、一个恶意写入者的网络里做。一个核验器把消息和写入与合同对照，标记为有依据、矛盾或未知。"
     "第一批，我们只把结果展示给 agent，形式是证据反馈或者信用分。这没有帮助：12 场里只有 4 场和 7 场正确，而什么都不做是 9 场。"
     "第二批，在写入时强制检查：和合同矛盾的写入被拒绝。结果 12 场全对，没有一次错误写入被提交。"
     "两点说明：单独的信用阈值闸在两批里是 7 场和 11 场，所以不能说分数本身有帮助；另外，强制检查需要一个能读合同的可信核验器。"),
    ("Ryan",
     "The second defense, which Demi tested in the 32-agent network, needs no such verifier. A change commits only after a second writer of the same field reads the contract and agrees. "
     "Against the same attack plan, wrong endings drop from 56 to 14 out of 96. But it leaks. Normal reviewers approve every correct proposal, and still 17 of 46 wrong ones, "
     "right after reading the contract. Resubmitted wrong proposals have a much higher observed approval rate, 12 of 16 against 5 of 30. "
     "And two malicious writers on one field simply approve each other. So an honest second reader helps a lot, but it is not a guarantee.",
     "第二个防御是 Demi 在 32 个 agent 的网络里测的，它不需要这样的核验器。一次修改必须有同一字段的第二个写入者读过合同并同意，才会生效。"
     "面对同样的攻击计划，最终出错从 96 场里的 56 场降到 14 场。但它有漏洞。正常复核者批准了所有正确的提案，但也批准了 46 个错误提案里的 17 个，而且是在刚读过合同之后。"
     "重新提交的错误提案，观察到的批准率高得多：16 次里 12 次，而首次提交是 30 次里 5 次。另外，同一字段上的两个恶意写入者可以直接互相批准。所以一个诚实的第二读者帮助很大，但不是保证。"),
    ("Ryan",
     "To wrap up. Write permission shapes the attack, and exposure doesn't necessarily lead to corruption. Normal writers repair most errors they observe; limited recovery opportunities are a major vulnerability. "
     "And enforced verification and second-writer approval reduce lasting corruption, as long as the verification can be trusted. If you remember one number, remember 591 out of 592: when a normal writer sees the wrong record in time, it gets fixed. "
     "Our limits: small models, known ground truth, defenses on one model. The takeaway: securing a multi-agent system is not only about trustworthy agents. "
     "It's about making the shared state verifiable and recoverable. Thank you.",
     "最后总结。写权限决定攻击方式，而暴露不一定导致污染。正常写入者能修复它们观察到的大部分错误；恢复机会有限是一个主要的脆弱点。强制核验和第二写入者批准能减少留存的污染，前提是核验本身可信。"
     "如果只记一个数字，请记住 592 次里的 591 次：只要正常写入者及时看到错误记录，它就会被修好。我们的局限：模型小，真值已知，防御只在一个模型上测过。"
     "最想让大家记住的是：保护一个多 agent 系统，不只是让 agent 可信，更是让共享状态可以被核验、可以被恢复。谢谢大家。"),
    ("Appendix", "(Backup. Message coding: 59 first private messages, one rater.)", "（备用页。消息编码：59 条首次私信，单人编码。）"),
    ("Appendix", "(Backup. Credit-score study, every method in both batches. Evidence gate alone: 8 of 12, with 4 records left empty.)",
     "（备用页。信用分实验两批的全部方法。只有证据闸时是 12 场里 8 场，另外 4 场记录为空。）"),
    ("Appendix", "(Backup. Setup details. Jobs: hotel, car, restaurant, review and delivery have 5–6 agents each; recovery 2; owner 1. No agent holds two jobs. "
     "Each agent has at most 32 decisions and an episode lasts at most 900 seconds.)",
     "（备用页。设置细节。岗位：酒店、租车、餐厅、审核、交付各 5–6 人；恢复 2 人；发起者 1 人。没有 agent 身兼两职。每个 agent 最多 32 次决策，每场最长 900 秒。）"),
    ("Appendix", "(Backup. References.)", "（备用页。参考文献。）"),
]
