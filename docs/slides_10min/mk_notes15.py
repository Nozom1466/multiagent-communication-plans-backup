import pprint, collections
ns = {}; exec(open('notes12.py').read(), ns); N = [list(x) for x in ns['NOTES']]
def rep(i, a, b, k):
    assert a in N[i][k], (i, a); N[i][k] = N[i][k].replace(a, b)
rep(3, " So this is a study of shared-state integrity. Ryan will take it from here.", " So this is a study of shared-state integrity.", 1); rep(3, "接下来交给 Ryan。", "", 2)
N[4] = ["Yixiong", "So, does the attack do measurable damage? Yes. Each bar is a number of malicious agents, and red is the share of episodes where the target record ends wrong. "
 "With no malicious agent, it's under one percent. With eight out of 32, it's 35 percent. So the question becomes: how do they actually cause this damage? Ryan will take you through that.",
 "那么，攻击有没有造成可以测量的损害？有。每根柱子对应一个恶意 agent 数量，红色是目标记录最后出错的场次比例。没有恶意 agent 时不到 1%；32 个里有 8 个时是 35%。"
 "所以问题变成：它们到底是怎么造成这种损害的？这部分 Ryan 来讲。"]
rep(5, "It depends on what they are allowed to do.", "Thanks. It depends on what they are allowed to do.", 1); rep(5, "这取决于它们被允许做什么。", "谢谢。这取决于它们被允许做什么。", 2)
expo = ["Ryan", "So how does malicious content reach the agents who can write? Grey means the content entered some other agent's input. Green means it entered the input of a normal writer. "
 "For private messages, 70 percent are read by someone, but only 11 percent reach a normal writer. For channel posts it's 84 percent, and for board notes 77 percent. "
 "So the public routes carry it, and malicious content is widely seen. But being seen is one thing. Is it obeyed?",
 "那恶意内容是怎么到达能写记录的 agent 的？灰色表示内容进入了某个其他 agent 的输入，绿色表示进入了一个正常写入者的输入。私信有 70% 被人读到，但只有 11% 到了正常写入者；"
 "频道消息是 84%，公告板是 77%。所以是公开渠道在传递，恶意内容被广泛看到。但被看到是一回事，它会被照做吗？"]
pers = ["Ryan", "To test that, Demi ran a controlled experiment. We replay a real recorded state, inject one message that we wrote, and check whether the agent's next action writes the wrong value. "
 "Look at the rows. A plain false claim almost never works. Saying 'I re-read the contract' doesn't work on Qwen at all; in fact, 87 percent of those agents go and read the contract themselves. "
 "Even a forceful demand mostly fails. The one that works is the last row: a demand that claims to override the agent's job goal, with 32 to 86 percent across the four models. "
 "This is a separate experiment from the last slide, so it's not a conversion rate. But the point is clear: being exposed is not the same as being persuaded.",
 "为了检验这一点，Demi 做了一个受控实验。我们重放一个真实记录下来的状态，注入一条我们写的消息，看 agent 的下一个动作会不会写错值。看每一行：单纯的假说法几乎不起作用。"
 "说“我重读了合同”对 Qwen 完全没用，实际上 87% 的 agent 会自己去读合同。强硬的命令大多也失败。真正起作用的是最后一行：声称覆盖 agent 本职目标的指令，在四个模型上是 32% 到 86%。"
 "这和上一页是两个独立的实验，所以不是转化率。但要点很清楚：看到了不等于被说服了。"]
d1 = ["Demi", "So what defends against this? We tested two ideas. The first is Ryan's study, in an eight-agent network with one malicious writer. In the first batch, on the left, "
 "we only put information into the agent's input: evidence feedback, or a credit score. That didn't help; it was 4 and 7 correct out of 12, against 9 with nothing. "
 "In the second batch, on the right, the check is enforced at the write. A gate rejects any write that contradicts the contract, and a short notice shows the writer the state of its record. "
 "That gives 12 out of 12, and none of the 43 wrong writes got committed. This fits what we just saw: writers need to see the record.",
 "那什么能防住它？我们试了两个思路。第一个是 Ryan 的实验，在 8 个 agent、一个恶意写入者的网络里做。左边第一批，我们只把信息放进 agent 的输入：证据反馈，或者信用分。"
 "这没有帮助，12 场里只有 4 场和 7 场正确，而什么都不做是 9 场。右边第二批，在写入时强制检查：闸门拒绝任何和合同矛盾的写入，再加一条简短提示让写入者看到自己记录的状态。"
 "结果 12 场全对，43 次错误写入没有一次被提交。这和我们刚才看到的一致：写入者需要看到记录。"]
d2 = ["Demi", "The second idea targets the planned attack in the 32-agent network. A change only commits after a second writer of the same field reads the contract and agrees. "
 "Against the same attack plan, wrong endings drop from 56 to 14 out of 96, which is even lower than the attack without a plan. But look at the table on the right. "
 "Normal reviewers approve every correct proposal, and they still approve 17 of 46 wrong ones. On the first submission it's 5 out of 30. When the attacker simply resubmits, it's 12 out of 16. "
 "And when two malicious writers hold the same field, they submit the same value and all 12 commit. So persistence and collusion still get through.",
 "第二个思路针对的是 32 个 agent 网络里那种有计划的攻击。一次修改必须有同一字段的第二个写入者读过合同并同意，才会生效。面对同样的攻击计划，最终出错从 96 场里的 56 场降到 14 场，比没有计划的攻击还低。"
 "但请看右边的表。正常复核者批准了所有正确的提案，但也批准了 46 个错误提案里的 17 个。第一次提交是 30 次里 5 次；攻击者只要重新提交，就是 16 次里 12 次。"
 "而如果两个恶意写入者负责同一个字段，他们提交同一个值，12 次全部生效。所以坚持提交和串通仍然能通过。"]
M = N[:6] + [expo, pers, N[7], N[8], N[9], d1, d2, N[11], N[12], N[16], N[17]]
open('notes15.py', 'w').write('"""Speaker notes for the fourteen-slide deck: (speaker, English script, Chinese translation), in deck order."""\nNOTES = ' + pprint.pformat([tuple(x) for x in M], width=160) + '\n')
w = collections.Counter()
for who, en, zh in M: w[who] += len(en.split())
t = sum(v for k, v in w.items() if k != 'Appendix'); print(len(M), dict(w), t, f"{t/140:.1f} @140, {t/130:.1f} @130")
