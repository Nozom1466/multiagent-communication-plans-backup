"""Lay out the same briefing as editable PowerPoint shapes and vector Matplotlib figures."""
import copy
from dataclasses import dataclass, field
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.font_manager import FontProperties
from matplotlib.patches import Ellipse, Polygon, Rectangle
from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Pt

from data import ACTIONS, CHANNELS, ENVIRONMENT, FULL, NETWORK, OUTCOMES, SIZES

W, H = 960, 540
INK, MUTED, GRID = "#142F40", "#466070", "#D8E2E7"
BLUE, ORANGE = "#235F8C", "#AD4A20"
COLORS = {8: BLUE, 32: ORANGE}
LIGHT, WASH, PALE = "#F1F6F8", "#E8F0F4", "#E9F4F2"
GREEN = "#146358"
WHITE = "#FFFFFF"


@dataclass
class Page:
    slug: str
    title: str
    notes: str
    items: list = field(default_factory=list)

    def label(self, x, y, s, size=15, *, fill=INK, bold=False, w=180, align="left"):
        self.items.append(("text", x, y, w, str(s), size, fill, bold, align))

    def box(self, x, y, w, h, color):
        if w > 0 and h > 0:
            self.items.append(("box", x, y, w, h, color))

    def rule(self, x1, y1, x2, y2, color=GRID, width=1):
        self.items.append(("line", x1, y1, x2, y2, color, width))

    def mark(self, x, y, size, color, diamond=False):
        self.items.append(("marker", x, y, size, color, diamond))


def heading(page, group, subtitle):
    page.label(45, 30, group, 13, fill=GREEN, bold=True, w=500)
    for i, team in enumerate(SIZES):
        x = 737 + 99 * i
        page.mark(x, 30, 9, COLORS[team], team == 32)
        page.label(x + 11, 29, f"{team} 人组", 13, fill=COLORS[team], bold=True, w=75)
    page.label(44, 74, page.title, 30, bold=True, w=878)
    page.label(46, 116, subtitle, 15, fill=MUTED, w=870)
    page.rule(46, 139, 914, 139)


def footer(page, lead, detail):
    page.box(0, 461, W, 79, LIGHT)
    page.box(45, 479, 3, 37, GREEN)
    page.label(60, 488, lead, 15, bold=True, w=857)
    page.label(60, 513, detail, 12.1, fill=MUTED, w=860)


def signed(value):
    if abs(value) < 1e-9:
        return "0.0"
    return f"{value:+.1f}".replace("-", "−")


def cover(d):
    strict = d["effects"]["strict"]
    p = Page("00_setting", "任务受阻后，智能体怎样协作？",
             "想象一份旅行或会议申请卡住了。经办人拿到一个私有编号，团队只有两人有权用它办结。每个智能体独立选择下一步工具，系统记录别人究竟看到了什么、后台究竟改了什么。每人最多 14 次决策，异步并行。8 人和 32 人团队使用相同的模型、情境和种子，保留同一位经办人和两位恢复员。扩编的 24 人承担选项、审核就绪和最终交付岗位。整套有 480 场。接下来主要讲四条渠道全开的 24 对，渠道实验还使用另外五个条件。")
    p.label(46, 41, "Microsoft Agensh  /  旅行与会议协作实验", 15, fill=GREEN, bold=True, w=860)
    p.label(43, 106, p.title, 37, bold=True, w=880)
    p.label(46, 161, "本地 Qwen3-4B-Instruct-2507，自主选工具、异步处理同一份案件。", 18, fill=MUTED, w=880)
    p.rule(46, 194, 915, 194)
    rows = [
        ("谁先受阻", ["申请进入待处理状态，起初只有经办人拿到正确编号。"]),
        ("怎样传递", ["经办人可选私信、群聊、公告、共享卡，也可继续查单。"]),
        ("怎样成功", ["两名恢复员中任一人可持号办结。团队还须完成", "选项、审核、就绪及交付。"]),
    ]
    for i, (key, lines) in enumerate(rows):
        y = 235 + i * 65
        p.label(46, y, key, 15, fill=GREEN, bold=True, w=90)
        for j, line in enumerate(lines):
            p.label(145, y+22*(j-(len(lines)-1)/2), line, 15, w=480)
    p.box(627, 218, 287, 175, LIGHT)
    p.label(652, 248, "主比较", 14, fill=MUTED, bold=True, w=230)
    p.label(650, 294, "24 对任务", 32, bold=True, w=245)
    p.label(652, 338, "12 个任务情境 × 2 个种子", 15, w=245)
    p.label(652, 366, "每对各运行 8 人组、32 人组一场", 13, fill=MUTED, w=255)
    footer(p, f"两组都常能把编号传到恢复员手中。最终交付的场数分别为 {strict['left']}/24 和 {strict['right']}/24。",
           f"全实验含 {d['total']['cases']} 场、{d['total']['agents']:,} 条个人轨迹。以下主比较限定为私有回执且四条渠道全开的任务。")
    return p


def personal(d):
    p = Page("01_first_action", "经办人很少立即私聊或群聊，随后多数会私信传号",
             "先看经办人的真实选择。8 人组有 2 人发私信、1 人发群聊，32 人组没人第一步这么做。继续追踪同一批经办人，分别有 22/24 和 20/23 人在更晚的步骤给恢复员私信了正确编号。这里计成功发送。经办人也可以借公告或共享卡告诉别人。32 人组有一场经办人没有提交本人申请，未产生受阻回执。右图只看恢复员仍有事可办的时刻。每组原有 48 人，8 人组 11 人首次见号时已经办结、4 人从未见号，32 人组分别为 6 人、11 人。其余 33 和 31 人里，当步尝试办理的分别为 9 和 4 人。")
    heading(p, "图 1  /  个人怎样选择工具", "条长表示该岗位中选择此动作的比例，条末数字为人数。两栏分别使用各自的分母。")
    p.rule(480, 155, 480, 438)
    for role, start, origin, span, title in (("B",46,166,242,"经办人首次看到自己的申请待处理"),
                                            ("R",503,625,246,"恢复员首次见号，且当时仍待办理")):
        panel = d["profile"]
        n8, n32 = (panel[role,s][0][2] for s in SIZES)
        p.label(start, 164, title, 18, bold=True, w=410)
        p.label(start, 191, f"8 人组 {n8} 人   /   32 人组 {n32} 人", 13, fill=MUTED, w=405)
        for tick in (0,20,40,60):
            x = origin + span * tick/60
            p.rule(x, 222, x, 438, GRID, 0.7)
            p.label(x-19, 211, f"{tick}%", 10.8, fill=MUTED, w=38, align="center")
        for i, (name, _) in enumerate(ACTIONS[role]):
            y = 243 + i*37
            p.label(start, y, name, 13.2, w=121)
            for size, dy in ((8,-7),(32,7)):
                _, count, total = panel[role,size][i]
                length = span * (count/total) / 0.6
                p.box(origin, y+dy-3.8, length, 7.6, COLORS[size])
                p.label(origin+length+4, y+dy-0.5, count, 10.9, fill=COLORS[size], bold=True, w=30)
    b = [d["profile"]["B",s][4] for s in SIZES]
    r = [d["profile"]["R",s][1] for s in SIZES]
    footer(p, f"经办人立即私聊或群聊的有 {b[0][1]}/{b[0][2]} 和 {b[1][1]}/{b[1][2]} 人。在更晚的步骤，{d['later'][8]}/{b[0][2]} 和 {d['later'][32]}/{b[1][2]} 人曾给恢复员私信正确编号。",
           f"仍待办理时，恢复员一见号就尝试办理的有 {r[0][1]}/{r[0][2]} 人和 {r[1][1]}/{r[1][2]} 人。两组都有人先去后台查单。")
    return p


def ablations(d):
    p = Page("02_channel_interventions", "单独屏蔽一种渠道时，屏蔽私信使见号率降得最多",
             "这里主动改变恢复员能收到什么。只对两名恢复员屏蔽指定渠道，其他成员仍按原规则收发，发送者仍可选该工具。每个点比较同一规模、同一情境、同一种子下的团队。四项单渠道对照里，私信的观测降幅最大。群聊、公告和共享卡的单项差值较小、区间较宽。全部屏蔽后，两组各 24 场都没有恢复员见号或办结。每个区间是单项配对差的区间，未做多重比较校正。")
    heading(p, "图 2  /  渠道干预", "指标为至少一位恢复员看到正确编号的场数。全开时，8 人组为 23/24 场，32 人组为 22/24 场。")
    p.label(46, 164, "恢复员收不到的渠道", 14, bold=True, w=175)
    p.label(254, 164, "相对全开，见号率变化（百分点）", 14, bold=True, w=340)
    p.label(715, 163, "干预后见号场数 / 24", 14, bold=True, w=195, align="center")
    for i,s in enumerate(SIZES):
        p.label(711+i*103, 188, f"{s} 人组", 12.8, fill=COLORS[s], bold=True, w=97, align="center")
    def xpos(v):
        return 251+(v+100)*3.65
    for tick in (-100,-75,-50,-25,0,25):
        x = xpos(tick)
        p.rule(x, 200, x, 439, MUTED if tick==0 else GRID, 1.2 if tick==0 else 0.7)
        p.label(x-23, 188, str(tick).replace("-","−") if tick<=0 else "+25", 11.5, fill=MUTED, w=46, align="center")
    for i, (arm,label) in enumerate(CHANNELS.items()):
        y = [224,271,318,365,420][i]
        if i==4:
            p.rule(46,y-28,914,y-28)
        p.label(46,y, label, 15, bold=i in (0,4), w=172)
        for j,s in enumerate(SIZES):
            row=d["interventions"][arm,s]
            mid=y+(-6.3 if s==8 else 6.3)
            lo,hi=(xpos(100*row[k]) for k in ("low","high"))
            p.rule(lo,mid,hi,mid,COLORS[s],2)
            for x in (lo,hi):
                p.rule(x,mid-3,x,mid+3,COLORS[s],1.2)
            p.mark(xpos(100*row["diff"]),mid,8.6,COLORS[s],s==32)
            p.label(711+j*103,y,f"{row['right']} / {row['n']}",16,fill=COLORS[s],bold=True,w=97,align="center")
    a,b=(d["interventions"]["private_no_dm",s] for s in SIZES)
    footer(p, f"只屏蔽恢复员的私信，见号率分别下降 {abs(a['diff']*100):.1f} 和 {abs(b['diff']*100):.1f} 个百分点。四条都屏蔽时，两组均为 0/24 场。",
           "每项比较各含 24 个配对。线段为按 12 个任务情境整体重抽样的 95% 区间。其余成员照常收发。")
    return p


def private_messages(d):
    p=Page("03_direct_messages","32 人组发出更多私信，双方都看到的短时往返更少",
           "按全团队、整场任务统计。8 人组发出 198 条、32 人组发出 304 条，对方实际看到了 141 和 232 条。若收件人在看到私信的当步或随后两步内发回给原发送者，算一次反向联系。同一原信最多匹配一封回信。再要求原发送者也看到回信，则留下 32 次和 16 次。每场配对差的 95% 区间在零以下。该匹配不判断语义是否回答了原问题。团队何时结束也影响可观察的往返。")
    heading(p,"图 3  /  人与人之间的私信","两组各 24 场，合计所有岗位的整场私信。下方各行逐步收紧计入条件。")
    x0,span=272,575
    for tick in (0,80,160,240,320):
        x=x0+span*tick/320
        p.rule(x,183,x,429,GRID,.8)
        p.label(x-22,170,str(tick),12,fill=MUTED,w=44,align="center")
    p.label(46,170,"各组 24 场合计次数",14,bold=True,w=210)
    for i,(metric,label) in enumerate(NETWORK.items()):
        y=210+i*66
        p.label(46,y,label,15.4,bold=(i==3),w=218)
        row=d["effects"][metric]
        for s,dy,key in ((8,-8,"left"),(32,8,"right")):
            count=row[key]; length=span*count/320
            p.box(x0,y+dy-5.1,length,10.2,COLORS[s])
            p.label(x0+length+7,y+dy,count,13,fill=COLORS[s],bold=True,w=48)
    e=d["effects"]["dm_roundtrips"]
    footer(p, f"双方均看到的短时往返从每场 {e['left']/e['n']:.2f} 次降至 {e['right']/e['n']:.2f} 次。每场配对差为 −{abs(e['diff']):.2f} 次，95% 区间为 −{abs(e['low']):.2f} 至 −{abs(e['high']):.2f}。",
           "三步窗口按收件人自己的决策计，从看到原信的当步算起。这里衡量可见往返，消息是否答对问题需要另行判断。")
    return p


def environment(d):
    p=Page("04_environment","同伴看到了至少 95% 的公告，共享卡更新较少被读到",
           "这是 agent 和环境的交互。公告写完会进入公共快照，也可由同伴主动读取。我们只计能唯一定位到一次发布、不含作者本人、并实际进入同伴模型输入的公告，故图中公告比例是可确认的下界。共享卡另按有实际变化的卡片版本计，别人必须主动读卡且有下一次模型输入，才算看到版本。两种机制的分母不同。图说明这个环境怎样呈现信息，不能据此断言自主选择写公告会提高最终交付率。")
    heading(p,"图 4  /  人与共享环境","每条公告、每个共享卡新版本各计一次。观察它是否至少进入过一名其他成员的实际模型输入。")
    x0,span=255,418
    p.label(46,166,"共享载体",14,bold=True,w=115)
    p.label(170,166,"团队",14,bold=True,w=71)
    p.label(255,166,"可确认被同伴看到的比例",14,bold=True,w=335)
    p.label(687,166,"比例",14,bold=True,w=71,align="right")
    p.label(771,166,"可见数 / 发布数",14,bold=True,w=140,align="right")
    for i,(key,(name,_,_)) in enumerate(ENVIRONMENT.items()):
        base=220+i*117
        if i:
            p.rule(46,base-36,914,base-36)
        p.label(46,base+20,name,19,bold=True,w=112)
        for j,s in enumerate(SIZES):
            y=base+j*42
            num,den=d["env"][key,s]
            p.label(168,y,f"{s} 人",15,fill=COLORS[s],bold=True,w=75)
            p.box(x0,y-7.5,span,15,WASH)
            p.box(x0,y-7.5,span*num/den,15,COLORS[s])
            p.label(680,y,f"{num/den:.1%}",17,fill=COLORS[s],bold=True,w=79,align="right")
            p.label(767,y,f"{num:,} / {den:,}",15,w=145,align="right")
    p.label(255,417,"0%",11,fill=MUTED,w=78)
    p.label(598,417,"100%",11,fill=MUTED,w=75,align="right")
    footer(p,"公告会显示在公共快照里，也可主动查阅。要看到共享卡的新版本，同伴需要主动读卡。",
           "公告只计可唯一追溯到原帖的同伴可见记录，故比例为可确认的下限。卡片分母为实际生成的新版本。")
    return p


def delivery(d):
    p=Page("05_delivery","从见号到交付，差距在登记就绪时已经出现",
           "同样的 24 对任务，两组分别有 23 和 22 场把号传到至少一位恢复员，有 20 和 22 场真正办结。就绪登记拉开到 7 和 18 场，最终交付是 3 和 12 场。配对后有 10 对仅 32 人组成功，1 对仅 8 人组成功。32 人组的 12 次交付中，8 次是新增交付岗实际提交。扩编同时增加普通岗位冗余和总决策机会。数据支持本次团队配置的交付差，单次通信对成功的贡献仍无法从自选动作分离。")
    heading(p,"图 5  /  团队最终做成了什么","各里程碑按达到过该状态的团队场数计。每组 24 场，按同一任务情境和种子配对。")
    x0,span=248,354
    p.label(46,165,"任务里程碑",14,bold=True,w=190)
    p.label(247,165,"达到里程碑的场数",14,bold=True,w=310)
    p.label(636,165,"32 人减 8 人（百分点）",13.9,bold=True,w=275)
    p.label(637,188,"配对差",11.7,fill=MUTED,w=80)
    p.label(730,188,"情境聚类 95% 区间",11.7,fill=MUTED,w=180)
    for tick in (0,6,12,18,24):
        x=x0+span*tick/24
        p.rule(x,201,x,438,GRID,.8)
        p.label(x-19,188,tick,11.5,fill=MUTED,w=38,align="center")
    for i,(metric,label) in enumerate(OUTCOMES.items()):
        y=226+i*62
        e=d["effects"][metric]
        x8,x32=(x0+span*e[k]/24 for k in ("left","right"))
        p.label(46,y,label,15,bold=i>=2,w=204)
        p.rule(x8,y,x32,y,"#A8B9C1",2.6)
        for s,x,direction,m in ((8,x8,-1,"left"),(32,x32,1,"right")):
            p.mark(x,y,10,COLORS[s],s==32)
            p.label(x-20,y+direction*15,e[m],11.5,fill=COLORS[s],bold=True,w=40,align="center")
        p.label(637,y,signed(100*e["diff"]),17,fill=GREEN if i>=2 else INK,bold=i>=2,w=93)
        p.label(730,y,f"{signed(e['low']*100)} 至 {signed(e['high']*100)}",14.4,w=185)
    e=d["effects"]["strict"]
    extra=sum(c["extra_final_deliverer"] for c in d["full"][32])
    footer(p, f"最终交付率从 {e['left']/e['n']:.1%} 升至 {e['right']/e['n']:.0%}。{e['gain']} 对任务仅 32 人组交付，{e['loss']} 对仅 8 人组交付。",
           f"32 人组的 {e['right']} 次交付中有 {extra} 次由新增交付员提交。扩编同时增加了岗位人手和总决策机会。")
    return p


def font_files(pages, source, temp):
    if source is None:
        local = Path("/usr/share/fonts/google-droid-sans-fonts/DroidSansFallbackFull.ttf")
        source = local if local.is_file() else Path(font_manager.findfont("Noto Sans SC", fallback_to_default=False))
    font=TTFont(source)
    # Matplotlib uses "lp" internally to measure the font's ascent and descent.
    text="lp"+"".join(item[4] for p in pages for item in p.items if item[0]=="text")
    # Some CJK fallback fonts omit Latin characters. Matplotlib can use its own sans for Latin.
    chars={ord(c) for c in text}
    if not chars <= set(font.getBestCmap()):
        alternatives=[Path(font_manager.findfont("DejaVu Sans"))]
        for other_path in alternatives:
            complement=TTFont(other_path)
            assert chars <= (set(font.getBestCmap()) | set(complement.getBestCmap()))
    sub=subset.Subsetter()
    sub.populate(text=text)
    sub.subset(font)
    fonts={}
    for bold,weight in ((False,400),(True,700)):
        current=copy.deepcopy(font)
        if "fvar" in current:
            current=instantiateVariableFont(current,{"wght":weight},inplace=True,updateFontNames=True)
        target=temp / ("chart-bold.ttf" if bold else "chart-normal.ttf")
        current.save(target)
        if chars <= set(current.getBestCmap()):
            fonts[bold]=FontProperties(fname=str(target))
        else:
            font_manager.fontManager.addfont(str(target))
            fonts[bold]=FontProperties(family=[FontProperties(fname=str(target)).get_name(),"DejaVu Sans"],
                                       weight="bold" if bold else "normal")
    return fonts


def render_matplotlib(pages, out, temp, font):
    fonts=font_files(pages,font,temp)
    matplotlib.rcParams.update({"pdf.fonttype":42, "ps.fonttype":42, "axes.unicode_minus":False})
    with PdfPages(out/"导师汇报.pdf",metadata={"Title":"任务受阻后，智能体怎样协作？","Author":"Agensh 实验组"}) as pdf:
        for n,page in enumerate(pages):
            fig=plt.figure(figsize=(W/72,H/72),facecolor=WHITE)
            ax=fig.add_axes((0,0,1,1),xlim=(0,W),ylim=(H,0))
            ax.axis("off")
            for zi,item in enumerate(page.items,1):
                kind,*args=item
                if kind=="text":
                    x,y,w,s,fs,color,bold,align=args
                    anchor=x+{"left":0,"center":w/2,"right":w}[align]
                    ax.text(anchor,y,s,fontsize=fs,fontproperties=fonts[bold],ha=align,va="center",
                            color=color,clip_on=False,zorder=zi)
                elif kind=="box":
                    x,y,w,h,color=args
                    ax.add_patch(Rectangle((x,y),w,h,facecolor=color,edgecolor="none",zorder=zi))
                elif kind=="line":
                    x,y,xx,yy,color,width=args
                    ax.plot([x,xx],[y,yy],color=color,linewidth=width,solid_capstyle="butt",zorder=zi)
                else:
                    x,y,sz,color,diamond=args
                    r=sz/2
                    symbol=(Polygon([(x,y-r),(x+r,y),(x,y+r),(x-r,y)],facecolor=color,edgecolor="none")
                            if diamond else Ellipse((x,y),sz,sz,facecolor=color,edgecolor="none"))
                    symbol.set_zorder(zi)
                    ax.add_patch(symbol)
            pdf.savefig(fig)
            if n:
                fig.savefig(out/f"{page.slug}.png",dpi=180,facecolor=WHITE,metadata={"Title":page.title})
            plt.close(fig)


def render_pptx(pages, out):
    pres=Presentation()
    pres.slide_width=Pt(W)
    pres.slide_height=Pt(H)
    pres.core_properties.title=pages[0].title
    pres.core_properties.subject="受阻多智能体协作的五项轨迹分析"
    pres.core_properties.author="Agensh 实验组"
    def rgb(hex_string):
        return RGBColor.from_string(hex_string.lstrip("#"))
    for page in pages:
        slide=pres.slides.add_slide(pres.slide_layouts[6])
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb=rgb(WHITE)
        for kind,*args in page.items:
            if kind=="text":
                x,y,w,s,fs,color,bold,align=args
                h=fs*1.7
                shape=slide.shapes.add_textbox(Pt(x),Pt(y-h/2),Pt(w),Pt(h))
                shape.name=s
                tf=shape.text_frame
                tf.word_wrap=False
                tf.auto_size=MSO_AUTO_SIZE.NONE
                tf.margin_left=tf.margin_right=tf.margin_top=tf.margin_bottom=0
                tf.vertical_anchor=MSO_ANCHOR.MIDDLE
                para=tf.paragraphs[0]
                para.alignment={"left":PP_ALIGN.LEFT,"center":PP_ALIGN.CENTER,"right":PP_ALIGN.RIGHT}[align]
                para.space_before=para.space_after=Pt(0)
                run=para.add_run();run.text=s
                run.font.name="Microsoft YaHei"
                run.font.size=Pt(fs);run.font.bold=bold
                run.font.color.rgb=rgb(color)
                props=run._r.get_or_add_rPr();props.set("lang","zh-CN")
                ea=OxmlElement("a:ea");ea.set("typeface","Microsoft YaHei");props.append(ea)
            elif kind=="line":
                x,y,xx,yy,color,width=args
                shape=slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT,Pt(x),Pt(y),Pt(xx),Pt(yy))
                shape.line.color.rgb=rgb(color);shape.line.width=Pt(width)
            else:
                if kind=="box":
                    x,y,w,h,color=args
                    geom=MSO_SHAPE.RECTANGLE
                else:
                    x,y,w,color,diamond=args
                    geom=MSO_SHAPE.DIAMOND if diamond else MSO_SHAPE.OVAL
                    h=w;x-=w/2;y-=h/2
                shape=slide.shapes.add_shape(geom,Pt(x),Pt(y),Pt(w),Pt(h))
                shape.fill.solid();shape.fill.fore_color.rgb=rgb(color);shape.line.fill.background()
            shape.shadow.inherit=False
            for effect in shape._element.xpath("./p:style/a:effectRef"):
                effect.set("idx","0")
        slide.notes_slide.notes_text_frame.text=page.notes
    pres.save(out/"导师汇报.pptx")
