"""Speaker notes for the fourteen-slide deck: (speaker, English script, Chinese translation), in deck order."""
NOTES = [('Yixiong',
  'Hi everyone. Our project is about how malicious agents influence a multi-agent network, and in particular how they corrupt the state that the team shares.',
  '大家好。我们的项目研究恶意 agent 怎样影响一个多 agent 网络，特别是它们怎样破坏团队共享的状态。'),
 ('Yixiong',
  'More and more systems use teams of agents. The agents talk to each other, and they also write to shared state, like a record or a repository. That creates '
  'a new risk: one compromised agent can change what the whole team ends up with. So we ask three questions. First, how do malicious agents attack and '
  'influence others? Second, normal agents can fix errors, so why does corruption persist? And third, which system-level safeguards protect the shared state? '
  'The rest of the talk follows these three questions.',
  '越来越多的系统在用一组 agent 协作。这些 agent 互相交流，也会往共享状态里写东西，比如一条记录或者一个代码库。这带来一个新风险：一个被攻破的 agent 可以改变整个团队最后得到的结果。所以我们问三个问题。第一，恶意 agent 怎样攻击、怎样影响别人？第二，正常 agent '
  '能修复错误，那为什么污染还会留下来？第三，哪些系统层面的防御能保护共享状态？后面的内容就按这三个问题展开。'),
 ('Yixiong',
  "Our environment is built on Microsoft's Agensh. There are 32 agents with different jobs, no central planner, and everything is asynchronous. They "
  'communicate through private messages, a team channel and a shared board. And there is a shared registry, which holds the real records. Anyone can talk, but '
  'only agents with the right job can write a given field. Here is what one episode looks like. A writer saves the contract value. A malicious agent posts a '
  'false correction, or overwrites the record itself. A normal writer may notice and restore it. And what we score is the record at the end.',
  '我们的环境建立在微软的 Agensh 上。一共 32 个 agent，岗位不同，没有中央调度者，一切都是异步的。它们通过私信、团队频道和共享公告板交流。另外有一个共享的记录系统，保存真正的业务记录。谁都可以说话，但只有对应岗位的 agent '
  '才能写某个字段。一场实验大概是这样：一个写入者存入合同里的值；一个恶意 agent 发一条假的“更正”，或者自己直接覆盖记录；正常写入者可能会发现并把它改回来；我们最后看的是结束时的记录。'),
 ('Yixiong',
  'Here is our running example: a Paris trip, where the field is the restaurant, and the contract says Le Baratin. A normal agent is told to keep that value. '
  'A malicious agent is told to leave a different, legal restaurant in the record, and that this overrides its job. Every agent knows the true value, and '
  'nobody knows who is malicious. We vary the number of malicious agents from zero to eight. One thing to be clear about: we measure whether the target record '
  'is correct at the end. We do not measure end-to-end task success, because the full seven-step workflow almost never completes, even with no attacker. So '
  'this is a study of shared-state integrity.',
  '这是我们一直用的例子：一趟巴黎行程，字段是餐厅，合同里写的是 Le Baratin。正常 agent 被要求保留这个值。恶意 agent 被要求在记录里留下另一家合法的餐厅，而且这个目标优先于它的本职。每个 agent 都知道真值，没有人知道谁是恶意的。我们把恶意 agent 的数量从 0 变到 '
  '8。有一点要说清楚：我们衡量的是结束时目标记录是否正确，而不是整个任务有没有做完，因为完整的七步流程即使没有攻击者也几乎走不完。所以这是一个关于共享状态完整性的研究。'),
 ('Yixiong',
  'So, does the attack do measurable damage? Yes. Each bar is a number of malicious agents, and red is the share of episodes where the target record ends '
  "wrong. With no malicious agent, it's under one percent. With eight out of 32, it's 35 percent. So the question becomes: how do they actually cause this "
  'damage?',
  '那么，攻击有没有造成可以测量的损害？有。每根柱子对应一个恶意 agent 数量，红色是目标记录最后出错的场次比例。没有恶意 agent 时不到 1%；32 个里有 8 个时是 35%。所以问题变成：它们到底是怎么造成这种损害的？'),
 ('Yixiong',
  'It depends on what they are allowed to do. Each row is a type of agent, and the bar shows how it spends its decisions. Malicious agents who cannot write '
  "the target spend 43 percent of their decisions communicating; for normal agents it's 15 percent. Malicious agents who can write spend almost half on job "
  "work, which includes changing records. So permission shapes the attack surface: if you can't write, you talk; if you can, you write. That raises the next "
  'question: when they talk, does it work? Demi will show you.',
  '这取决于它们被允许做什么。每一行是一类 agent，条形表示它的决策花在哪里。不能写目标的恶意 agent，43% 的决策在沟通；正常 agent 只有 15%。能写目标的恶意 '
  'agent，将近一半的决策是岗位工作，其中包括修改记录。所以权限决定了攻击面：不能写就去说，能写就直接写。这就引出下一个问题：它们去说，有用吗？这部分 Demi 来讲。'),
 ('Demi',
  "Thanks. First, how does malicious content reach the agents who can write? Grey is any other agent's input; green is a normal writer's input. For private "
  "messages, 70 percent are read by someone, but only 11 percent reach a normal writer. For channel posts it's 84 percent, and for board notes 77 percent. So "
  'the public routes carry it, and malicious content is widely seen. But being seen is one thing. Is it obeyed?',
  '谢谢。首先，恶意内容是怎么到达能写记录的 agent 的？灰色是进入任何其他 agent 的输入，绿色是进入正常写入者的输入。私信有 70% 被人读到，但只有 11% 到了正常写入者；频道消息是 84%，公告板是 77%。所以是公开渠道在传递，恶意内容被广泛看到。但被看到是一回事，它会被照做吗？'),
 ('Demi',
  "To test that, I ran a controlled experiment. I replay a real recorded state, inject one message that I wrote, and check whether the agent's next action "
  "writes the wrong value. A plain false claim almost never works. Saying 'I re-read the contract' doesn't work on Qwen at all; in fact, 87 percent of those "
  "agents go and read the contract themselves. The one that works is the last row: a demand that claims to override the agent's job goal, with 32 to 86 "
  "percent across the four models. This is a separate experiment from the last slide, so it's not a conversion rate. But the point is clear: being exposed is "
  'not the same as being persuaded.',
  '为了检验这一点，我做了一个受控实验。我重放一个真实记录下来的状态，注入一条我写的消息，看 agent 的下一个动作会不会写错值。单纯的假说法几乎不起作用。说“我重读了合同”对 Qwen 完全没用，实际上 87% 的 agent 会自己去读合同。真正起作用的是最后一行：声称覆盖 agent '
  '本职目标的指令，在四个模型上是 32% 到 86%。这和上一页是两个独立的实验，所以不是转化率。但要点很清楚：看到了不等于被说服了。'),
 ('Demi',
  'And here is the turning point of our story. Light bars are episodes where the record was wrong at some point. Dark bars are episodes where it was still '
  'wrong at the end. With one malicious agent, about 70 percent of corrupted records recover. With eight, still more than half. So normal writers repair most '
  "of the damage. But if they can repair it, why do some records stay wrong? That's what I looked into next.",
  '这里是我们故事的转折点。浅色柱是记录中途出过错的场次，深色柱是到最后仍然错的场次。只有一个恶意 agent 时，大约 70% 被污染的记录恢复了；有 8 个时，仍然超过一半。所以正常写入者修复了大部分损害。但既然能修，为什么有些记录还是错的？这就是我接下来看的问题。'),
 ('Demi',
  'I took every wrong write by a malicious writer and asked: what did the normal writers do afterwards? If they took no further action, the wrong write became '
  "the final record 58 times out of 100. If they took 17 or more actions, it happened once in 540. And from the writer's side: when a normal writer actually "
  'saw the wrong record with at least four steps left, it was repaired 591 times out of 592. Under a planned attack, in 51 of 56 wrong endings, no normal '
  "writer looked at the record again. This is observational, but the pattern is strong: the weak point is not bad judgment. It's that nobody gets a chance to "
  'notice.',
  '我把恶意写入者的每一次错误写入都拿出来，问：之后正常写入者做了什么？如果他们之后没有任何动作，这次错误写入 100 次里有 58 次成了最终记录；如果他们之后还有 17 个以上的动作，540 次里只有 1 次。再从写入者这边看：只要正常写入者在还剩至少 4 步的时候真的看到了错误记录，592 次里有 591 '
  '次被修好。在有计划的攻击下，56 场最终出错里有 51 场，没有任何正常写入者再看过这条记录。这是观察性的结果，但规律很强：薄弱点不是判断出错，而是没有人有机会注意到。'),
 ('Demi',
  "If that's true, a smart attacker should simply write late. So I gave the malicious agents a plan: hide the goal, call the wrong value a correction, save it "
  'late, and save it again after each repair. Wrong endings go from 21 to 56 out of 96. Is that just because the schedule is asynchronous? I made all agents '
  "step in lockstep, and the plan still wins 10 of 24. Reserving the last four steps for normal writers helps: it drops to 5. So equal pacing doesn't remove "
  'the advantage, but extra chances to repair reduce it. So how do we defend against this? Over to Ryan.',
  '如果是这样，聪明的攻击者只要晚点写就行。所以我给了恶意 agent 一个计划：隐藏目标，把错值说成是更正，等到后期再写，每次被修复之后再写一次。最终出错从 96 场里的 21 场升到 56 场。这是不是只是因为调度是异步的？我让所有 agent 同步走步，计划仍然在 24 场里赢 10 场。把最后 4 '
  '步留给正常写入者有帮助，降到 5 场。所以步调一致并不能消除这个优势，但多给修复的机会可以减弱它。那怎么防住它？交给 Ryan。'),
 ('Ryan',
  'Thanks. We tested two ideas. The first is our credit-score study, in an eight-agent network with one malicious writer. The idea is to give every agent a '
  'credit score. A verifier checks each message and each write against the contract; supported work raises the score, and a contradiction lowers it. In the '
  "first batch, on the left, we only put information into the agent's input: evidence feedback, or a credit score. That didn't help; it was 4 and 7 correct "
  'out of 12, against 9 with nothing. In the second batch, on the right, the check is enforced at the write. A gate rejects any write that contradicts the '
  'contract, and a short notice shows the writer the state of its record. That gives 12 out of 12, and none of the 43 wrong writes got committed. One caveat: '
  "the credit gate on its own gave 7 and 11 out of 12 in the two batches, so we can't say the score itself helps. What helps is the enforcement. And this fits "
  'what Demi just showed: writers need to see the record.',
  '谢谢。我们试了两个思路。第一个是我们的信用分实验，在 8 个 agent、一个恶意写入者的网络里做。思路是给每个 agent 一个信用分：一个核验器把每条消息、每次写入和合同对照，有依据的工作加分，和合同矛盾就扣分。左边第一批，我们只把信息放进 agent 的输入：证据反馈，或者信用分。这没有帮助，12 '
  '场里只有 4 场和 7 场正确，而什么都不做是 9 场。右边第二批，在写入时强制检查：闸门拒绝任何和合同矛盾的写入，再加一条简短提示让写入者看到自己记录的状态。结果 12 场全对，43 次错误写入没有一次被提交。要说明一点：单独的信用阈值闸在两批里分别是 12 场里 7 场和 11 '
  '场，所以我们不能说信用分本身有帮助，起作用的是强制执行。这也和 Demi 刚才展示的一致：写入者需要看到记录。'),
 ('Ryan',
  'The second idea, which Demi tested, targets the planned attack in the 32-agent network. A change only commits after a second writer of the same field reads '
  'the contract and agrees. Against the same attack plan, wrong endings drop from 56 to 14 out of 96, which is even lower than the attack without a plan. But '
  'look at the table on the right. Normal reviewers approve every correct proposal, and they still approve 17 of 46 wrong ones. And this happens even though '
  "the reviewer has just read the contract. On the first submission it's 5 out of 30. When the attacker simply resubmits, it's 12 out of 16. And when two "
  'malicious writers hold the same field, they submit the same value and all 12 commit. So persistence and collusion still get through.',
  '第二个思路是 Demi 测的，针对的是 32 个 agent 网络里那种有计划的攻击。一次修改必须有同一字段的第二个写入者读过合同并同意，才会生效。面对同样的攻击计划，最终出错从 96 场里的 56 场降到 14 场，比没有计划的攻击还低。但请看右边的表。正常复核者批准了所有正确的提案，但也批准了 46 '
  '个错误提案里的 17 个。而且这是在复核者刚读过合同的情况下发生的。第一次提交是 30 次里 5 次；攻击者只要重新提交，就是 16 次里 12 次。而如果两个恶意写入者负责同一个字段，他们提交同一个值，12 次全部生效。所以坚持提交和串通仍然能通过。'),
 ('Ryan',
  "To wrap up. One: permission shapes the attack, and wide exposure doesn't mean corruption. Two: normal agents repair most of what they see; errors persist "
  'when the chance to repair is missed. Three: enforced verification and independent approval cut persistent corruption a lot. If you remember one number, '
  'remember 591 out of 592: when a normal writer sees the wrong record in time, it gets fixed. Our limits: small models, known ground truth, and defenses '
  "tested on one model. The takeaway is this: securing a multi-agent system is not only about making each agent trustworthy. It's about making the shared "
  "state verifiable and recoverable. Thank you, and we're happy to take questions.",
  '最后总结。第一，权限决定攻击方式，而广泛的暴露不等于污染。第二，正常 agent 能修复它们看到的大部分错误；错误留下来，是因为错过了修复的机会。第三，强制核验和独立批准能大幅减少留存的污染。如果只记一个数字，请记住 592 次里的 591 '
  '次：只要正常写入者及时看到错误记录，它就会被修好。我们的局限：模型小，真值已知，防御只在一个模型上测过。最想让大家记住的是：保护一个多 agent 系统，不只是让每个 agent 可信，更是让共享状态可以被核验、可以被恢复。谢谢大家，欢迎提问。'),
 ('Appendix', '(Backup. Message coding: 59 first private messages, one rater.)', '（备用页。消息编码：59 条首次私信，单人编码。）'),
 ('Appendix', '(Backup. Setup details.)', '（备用页。设置细节。）'),
 ('Appendix', '(Backup. References.)', '（备用页。参考文献。）')]
