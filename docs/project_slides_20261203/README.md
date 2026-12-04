# 整个项目汇报：恶意 agent 如何影响协作网络

新版按十分钟汇报重新拆页：**21 页主讲 + 1 页参考文献**，英文幻灯片，每页有中文讲稿和建议时间。

- [查看 PDF](project_slides.pdf) · [PPT，含中文备注](project_slides.pptx)
- [中文逐页讲稿](speaker_notes_zh.md) · [十分钟分工与页码](presentation_plan.md)
- [完整设定、prompt、数据口径和结果表](EVIDENCE.md) · [餐厅例子的目标 prompt 原文](source/goal_prompts.json)
- [逐页预览](rendered/) · [新增文献及图片来源](source/literature.json)

第一页只留题目和作者。第二页给研究问题与有文献支持的动机。第 3–6 页用图解释微软 Agensh、异步协作、任务改编及真实任务例子；第 7–13 页分别说明 32 人网络、同质/异质模型人数、恶意人数、两类成员的 context 和目标 prompt、工具、输出影响及受阻定义。第 14–21 页讲整体结果、三个 findings、防御和结论。第 22 页为参考文献。

建议 Tianshi Ming 讲 1–6 页，Ruohan Wang 讲 7–13 页，Yixiong Fang 讲 14–21 页，各 3 分 20 秒。此为建议安排和时间预算，尚未进行真人计时排练。

**设定修正：**核对全部实际 roster 后发现，A/C/E/Q/H 五类岗位各有 5–6 人（总计 29 人），不是固定地每类六人、交付五人；另外有请求发起者 1 人、结清人员 2 人。既有行为统计一直使用实际权限，因此图中结果不变。原始 setting 归档保留，新说明采用核实后的数字。

**结果边界：**32-agent 的 3,149 场无防御轨迹与 8-agent 防御实验分开。K=3 缺结果；信用反馈本身未显示改善；证据门槛加状态提示在 12 场写入攻击中保护目标，但完整交付仍为 0/36。没有把局部保护写成全系统可靠。

纯白、Arial、无箭头、无阴影；引用页脚保留可点击来源。作者：Tianshi Ming、Ruohan Wang、Yixiong Fang。

固定公开入口：[PDF](../../slides.pdf) · [PPT](../../project_slides.pptx) · [中文讲稿](../../project_speaker_notes_zh.md)。
