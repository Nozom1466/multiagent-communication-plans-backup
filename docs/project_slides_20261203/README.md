# 整个项目汇报：恶意 agent 如何影响协作网络

这是 **整个项目的新版 slides**，不是只讲 credit score 的旧版。10 页英文，附逐页中文 speaker notes 和讲稿。

- [查看 PDF](project_slides.pdf)
- [下载可编辑 PPT，内含中文备注](project_slides.pptx)
- [中文逐页讲稿](speaker_notes_zh.md)
- [详细设定、原始 prompt、数据口径和全部对比表](EVIDENCE.md)
- [逐页预览](rendered/)

前四页讲动机、Agensh 环境、数据集、两类目标及自主工具选择；第五页给整体性能；第六到八页讲三个 findings；最后两页解释 findings 如何支持防御设计，并展示已有防御结果。

**三个结论：**正常成员会转述恶意目标；发件人的目标类别不能直接决定消息内容是否可靠；看到自己的目标被反转后，成员也不一定会先查证。每页给出图的含义、具体观察和解释，讲稿按同样顺序展开。

**结果界限：**32-agent 研究与后来的 8-agent 防御实验分开报告。32-agent 新汇总使用 3,149 场现有无防御轨迹，K=3 尚缺数据。信用反馈本身没有显示改善；证据门槛加状态提示在 8-agent 的 12 场写入攻击中保护了目标字段，但该方法的 36 场完整交付仍为零。没有把局部保护写成整个系统已经可靠。

样式：纯白、Arial、统一浅色图、无箭头、无阴影，页脚只留页码。作者：Tianshi Ming、Ruohan Wang、Yixiong Fang。

公开仓库的简短入口：[PDF](../../slides.pdf)、[PPT](../../project_slides.pptx)、[中文讲稿](../../project_speaker_notes_zh.md)。详细资料以本目录为准；历史版本保留。
