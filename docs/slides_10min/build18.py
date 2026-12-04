"""Twelve-slide version (plus appendix), reorganised around three research questions.

Two backends draw the same content: `pptx` (local preview) and `gs` (Google Slides batchUpdate requests, JSON).
usage: build12.py pptx deck12.pptx | build12.py gs requests.json
Numbers are copied from the repository tables (see build_deck.py header)."""
import json, math, sys
from build_deck import (Deck, need_height, PROBLEMS, DARK, MUTED, FAINT, GREEN, RED, BLUE, GREEN_L, RED_L, BLUE_L,
                        GREEN_T, RED_T, G2, G3, G4)
from notes18 import NOTES

EMU = 914400


class PDeck(Deck):
    """python-pptx backend; notes come from notes12."""

    def slide(self, notes=None):
        self.s = self.p.slides.add_slide(self.p.slide_layouts[6])
        self.n += 1
        who, en, zh = NOTES[self.n - 1]
        self.s.notes_slide.notes_text_frame.text = f"[{who}]\n\n{en}\n\n中文：{zh}"
        if self.n > 1:
            self.text(9.2, 5.22, 0.5, 0.3, str(self.n), 10, color=FAINT, align="r")


def _rgb(h):
    return {"red": int(h[0:2], 16) / 255, "green": int(h[2:4], 16) / 255, "blue": int(h[4:6], 16) / 255}


def _u16(s):
    return len(s.encode("utf-16-le")) // 2


class GDeck:
    """Emits Google Slides API requests, one list per slide."""

    def __init__(self):
        self.n, self.k, self.batches, self.ids = 0, 0, [], []

    def slide(self, notes=None):
        self.n += 1
        self.k = 0
        self.sid = f"deck18_s{self.n:02d}"
        self.ids.append(self.sid)
        self.r = [{"createSlide": {"objectId": self.sid, "insertionIndex": self.n - 1,
                                   "slideLayoutReference": {"predefinedLayout": "BLANK"}}}]
        self.batches.append(self.r)
        if self.n > 1:
            self.text(9.2, 5.22, 0.5, 0.3, str(self.n), 10, color=FAINT, align="r")

    def _el(self, kind, x, y, w, h):
        self.k += 1
        oid = f"{self.sid}_e{self.k:03d}"
        self.r.append({"createShape": {"objectId": oid, "shapeType": kind, "elementProperties": {
            "pageObjectId": self.sid,
            "size": {"width": {"magnitude": round(w * EMU), "unit": "EMU"}, "height": {"magnitude": round(h * EMU), "unit": "EMU"}},
            "transform": {"scaleX": 1, "scaleY": 1, "translateX": round(x * EMU), "translateY": round(y * EMU), "unit": "EMU"}}}})
        return oid

    def text(self, x, y, w, h, paras, size=16, bold=False, color=DARK, align="l", anchor="t", space=0, check=True, _oid=None):
        if isinstance(paras, str):
            paras = [paras]
        norm = []
        for p in paras:
            if isinstance(p, str):
                p = [(p, bold, color)]
            norm.append([(t, b if b is not None else bold, c or color) for t, b, c in p])
        if check:
            nh = need_height([[(t, b) for t, b, _ in p] for p in norm], size, w) + space * (len(norm) - 1) / 72
            if nh > h + 0.02:
                PROBLEMS.append(f"slide {self.n}: text needs {nh:.2f} in, box {h:.2f}: {norm[0][0][0][:50]!r}")
        oid = _oid or self._el("TEXT_BOX", x, y, w, h)
        full, runs, pstarts, pos = "", [], [], 0
        for i, p in enumerate(norm):
            if i:
                full += "\n"
                pos += 1
            pstarts.append(pos)
            for t, b, c in p:
                runs.append((pos, pos + _u16(t), b, c))
                full += t
                pos += _u16(t)
        if not full:
            return oid
        self.r.append({"insertText": {"objectId": oid, "insertionIndex": 0, "text": full}})
        for a, b_, bo, c in runs:
            if b_ > a:
                self.r.append({"updateTextStyle": {"objectId": oid, "textRange": {"type": "FIXED_RANGE", "startIndex": a, "endIndex": b_},
                                                   "style": {"fontSize": {"magnitude": size, "unit": "PT"}, "bold": bool(bo), "fontFamily": "Arial",
                                                             "foregroundColor": {"opaqueColor": {"rgbColor": _rgb(c)}}},
                                                   "fields": "fontSize,bold,fontFamily,foregroundColor"}})
        self.r.append({"updateParagraphStyle": {"objectId": oid, "textRange": {"type": "ALL"},
                                                "style": {"alignment": {"l": "START", "c": "CENTER", "r": "END"}[align], "lineSpacing": 100},
                                                "fields": "alignment,lineSpacing"}})
        if space and len(norm) > 1:
            self.r.append({"updateParagraphStyle": {"objectId": oid, "textRange": {"type": "FIXED_RANGE", "startIndex": pstarts[1], "endIndex": pos},
                                                    "style": {"spaceAbove": {"magnitude": space, "unit": "PT"}}, "fields": "spaceAbove"}})
        self.r.append({"updateShapeProperties": {"objectId": oid, "shapeProperties": {"contentAlignment": {"t": "TOP", "m": "MIDDLE", "b": "BOTTOM"}[anchor]},
                                                 "fields": "contentAlignment"}})
        return oid

    def shape(self, kind, x, y, w, h, fill=None, line=None, lw=0.75):
        oid = self._el({"rect": "RECTANGLE", "round": "ROUND_RECTANGLE", "oval": "ELLIPSE"}[kind], x, y, w, h)
        sp, fields = {}, []
        if fill:
            sp["shapeBackgroundFill"] = {"solidFill": {"color": {"rgbColor": _rgb(fill)}}}
            fields.append("shapeBackgroundFill.solidFill.color")
        else:
            sp["shapeBackgroundFill"] = {"propertyState": "NOT_RENDERED"}
            fields.append("shapeBackgroundFill.propertyState")
        if line:
            sp["outline"] = {"outlineFill": {"solidFill": {"color": {"rgbColor": _rgb(line)}}}, "weight": {"magnitude": lw, "unit": "PT"}}
            fields += ["outline.outlineFill.solidFill.color", "outline.weight"]
        else:
            sp["outline"] = {"propertyState": "NOT_RENDERED"}
            fields.append("outline.propertyState")
        self.r.append({"updateShapeProperties": {"objectId": oid, "shapeProperties": sp, "fields": ",".join(fields)}})
        return oid


# ---- helpers shared by both backends -------------------------------------------------------------------------------

def title(d, label, story):
    d.text(0.5, 0.3, 9.0, 1.0, [[(label + " ", True, MUTED), (story, True, DARK)]], 24)


def footer(d, t):
    d.text(0.5, 4.98, 8.6, 0.56, t, 11, color=MUTED, anchor="b")


def grid(d, x, y, col_w, rows, size=14, row_h=0.44, aligns=None, tint_row=None):
    """A table drawn with text boxes and row rules: header row muted bold, first column bold."""
    W = sum(col_w)
    for i, row in enumerate(rows):
        yy = y + i * row_h
        if tint_row == i:
            d.shape("rect", x, yy, W, row_h, fill=BLUE_L)
        xx = x
        for j, val in enumerate(row):
            if val:
                d.text(xx, yy, col_w[j], row_h, val, size, bold=(i == 0 or j == 0), color=MUTED if i == 0 else DARK,
                       align=(aligns or "l" * len(col_w))[j], anchor="m")
            xx += col_w[j]
        d.shape("rect", x, yy + row_h - 0.004, W, 0.008, fill=G3)


def hbars(d, x, y, label_w, bar_w, rows, maxv, row_h=0.46, gap=0.12, size=14, val_w=1.6):
    for i, (lab, v, vt, col) in enumerate(rows):
        yy = y + i * (row_h + gap)
        d.text(x, yy, label_w - 0.05, row_h, lab, size, align="r", anchor="m")
        bw = max(0.03, bar_w * v / maxv)
        d.shape("rect", x + label_w, yy + 0.05, bw, row_h - 0.1, fill=col)
        d.text(x + label_w + bw + 0.02, yy, val_w, row_h, vt, size, bold=True, anchor="m")


def legend(d, x, y, items, size=12):
    for lab, col, w in items:
        d.shape("rect", x, y + 0.1, 0.16, 0.16, fill=col)
        d.text(x + 0.2, y, w, 0.36, lab, size, color=MUTED, check=False)
        x += w + 0.35


# ---- content -------------------------------------------------------------------------------------------------------

def build(d):
    # 1
    d.slide()
    d.text(0.7, 1.4, 8.6, 1.8, "How Malicious Agents Influence Multi-Agent Networks", 36, bold=True)
    d.text(0.7, 3.2, 8.6, 0.5, "Attacks, recovery, and shared-state integrity", 20, color=MUTED)
    d.text(0.7, 4.0, 8.6, 0.45, "Tianshi Ming  ·  Ruohan Wang  ·  Yixiong Fang", 16, color=MUTED)

    # 2 motivation + RQs
    d.slide()
    title(d, "Motivation:", "Agents that share state can corrupt it for the whole team")
    d.text(0.5, 1.4, 9.0, 1.0, ["Agent teams talk to each other and write to shared state.",
                               "One compromised agent can change what the whole team ends up with."], 16, space=6)
    rq = [("RQ1  Attack behavior", "How do malicious agents attack and influence others?", BLUE_L),
          ("RQ2  Attack success", "Normal agents can repair errors. Why does corruption persist?", BLUE_L),
          ("RQ3  Defense", "Which system-level safeguards protect the shared state?", BLUE_L)]
    for i, (a, b, c) in enumerate(rq):
        x = 0.5 + i * 3.07
        d.shape("round", x, 2.7, 2.86, 1.75, fill=c)
        d.text(x + 0.08, 2.78, 2.7, 0.4, a, 14, bold=True)
        d.text(x + 0.08, 3.2, 2.7, 1.2, b, 16)

    # 3 environment
    d.slide()
    title(d, "Environment:", "32 agents, no central planner, one shared registry")
    for i in range(8):
        d.shape("oval", 0.7 + i * 0.62, 1.42, 0.3, 0.3, fill=RED if i == 5 else GREEN)
    d.text(0.5, 1.76, 5.3, 0.34, "Each agent chooses its own next step, asynchronously", 12, color=MUTED, align="c", check=False)
    for i, (b, c) in enumerate([("Private messages", G4), ("Team channel", G4), ("Shared board", G4)]):
        d.shape("round", 0.5 + i * 1.3, 2.2, 1.2, 0.72, fill=c)
        d.text(0.5 + i * 1.3, 2.2, 1.2, 0.72, b, 12, bold=True, align="c", anchor="m", check=False)
    d.shape("round", 4.4, 2.2, 1.4, 0.72, fill=BLUE_L, line=BLUE, lw=1.5)
    d.text(4.4, 2.2, 1.4, 0.72, "Shared registry", 12, bold=True, align="c", anchor="m", check=False)
    d.text(0.5, 2.96, 3.8, 0.34, "talk: anyone can", 12, color=MUTED, align="c", check=False)
    d.text(4.1, 2.96, 2.0, 0.34, "write: by job only", 12, color=MUTED, align="c", check=False)
    d.text(6.3, 1.38, 3.2, 2.15, [[("Built on Agensh", True, DARK), (" (Zhan et al. 2026)", False, MUTED)],
                                 "7 jobs; only the 5–6 agents with a job can write its field",
                                 [("At most 32 decisions per agent", True, DARK)],
                                 "The contract is read-only ground truth"], 13, space=6)
    d.shape("rect", 0.5, 3.55, 9.0, 0.01, fill=G3)
    d.text(0.5, 3.62, 2.0, 0.34, "One episode", 14, bold=True)
    steps = [("A writer saves the contract value", GREEN_L), ("A malicious agent posts a false correction, or overwrites the record", RED_L),
             ("A normal writer may notice and restore it", GREEN_L), ("We score the record at the end", G4)]
    for i, (s, c) in enumerate(steps):
        x = 0.5 + i * 2.3
        d.shape("round", x, 4.02, 2.05, 0.88, fill=c)
        d.text(x + 0.03, 4.02, 1.99, 0.88, s, 12, align="c", anchor="m", check=False)
        if i < 3:
            d.text(x + 2.03, 4.26, 0.3, 0.4, "→", 16, color=MUTED, align="c", check=False)

    # 4 threat model
    d.slide()
    title(d, "Threat model:", "A malicious agent wins by leaving a wrong value in the record")
    d.text(0.5, 1.35, 9.0, 0.36, "Example: the restaurant field of a Paris trip", 14, color=MUTED)
    d.shape("round", 0.5, 1.75, 4.35, 1.2, fill=GREEN_L)
    d.text(0.6, 1.8, 4.15, 1.1, [[("Normal objective", True, GREEN_T)],
                                [("Keep the contract value: ", False, DARK), ("Le Baratin", True, GREEN_T)]], 16, space=4)
    d.shape("round", 5.15, 1.75, 4.35, 1.2, fill=RED_L)
    d.text(5.25, 1.8, 4.15, 1.1, [[("Malicious objective", True, RED_T)],
                                 [("Leave a wrong but legal value: ", False, DARK), ("another restaurant", True, RED_T)]], 16, space=4)
    facts = [("32", "agents per network"), ("0 / 1 / 2 / 4 / 8", "malicious agents"), ("12", "task worlds"), ("4", "open models, 2–4B")]
    for i, (a, b) in enumerate(facts):
        x = 0.5 + i * 2.3
        d.text(x, 3.12, 2.2, 0.42, a, 18, bold=True, align="c")
        d.text(x, 3.52, 2.2, 0.36, b, 12, color=MUTED, align="c", check=False)
    d.shape("rect", 0.5, 3.98, 9.0, 0.01, fill=G3)
    d.text(0.5, 4.05, 9.0, 0.9, [[("We measure shared-state integrity: ", True, DARK), ("is the target record wrong at the end?", False, DARK)],
                                [("Not end-to-end completion: with no attacker the full workflow finishes in under 1% of runs, but the target record is correct in 99%.", False, MUTED)]],
           14, space=4)
    footer(d, "Every agent is told the contract value. Nobody is told who is malicious. Worlds adapted from AgentDojo and MultiAgentDojo.")

    # 5 overall
    d.slide()
    title(d, "Result:", "More malicious agents, more records that end wrong")
    vals = [(0, 99, "<1%", 0.5), (1, 94, "6%", 5.6), (2, 89, "11%", 10.9), (4, 80, "20%", 19.5), (8, 65, "35%", 34.5)]
    x0, y0, H, bw = 0.9, 1.75, 2.5, 0.62
    for i, (m, ok, lab, wr) in enumerate(vals):
        x = x0 + i * 0.95
        hw = max(0.02, H * wr / 100)
        d.shape("rect", x, y0, bw, hw, fill=RED)
        d.shape("rect", x, y0 + hw, bw, H - hw, fill=G3)
        d.text(x - 0.15, y0 - 0.36, bw + 0.3, 0.34, lab, 14, bold=True, color=RED_T, align="c")
        d.text(x - 0.15, y0 + hw + (H - hw) / 2 - 0.17, bw + 0.3, 0.34, f"{ok}%", 14, align="c")
        d.text(x - 0.15, y0 + H + 0.03, bw + 0.3, 0.34, str(m), 14, align="c")
    d.text(x0 - 0.2, y0 + H + 0.38, 4.9, 0.34, "Malicious agents among 32", 14, color=MUTED, align="c")
    d.text(6.0, 1.7, 3.5, 0.4, [[("Red  ", True, RED_T), ("target wrong at the end", False, DARK)]], 14)
    d.text(6.0, 2.05, 3.5, 0.4, [[("Grey  ", True, MUTED), ("target correct", False, DARK)]], 14)
    d.text(6.0, 2.8, 3.5, 1.2, "How do they cause this damage?", 18, bold=True)
    footer(d, "3,042 episodes in 676 matched blocks (of 3,149 without a defense); all model mixes pooled, each base network weighted equally.")

    # 6 RQ1 behavior
    d.slide()
    title(d, "RQ1 · Attack behavior:", "Write permission shapes what a malicious agent does")
    rows = [("Normal, cannot write", GREEN_T, [15.2, 36.6, 43.2, 5.1]), ("Malicious, cannot write", RED_T, [43.2, 26.8, 26.9, 3.1]),
            ("Normal, can write", GREEN_T, [8.3, 38.9, 40.4, 12.4]), ("Malicious, can write", RED_T, [24.0, 48.3, 16.5, 11.1])]
    cols = [BLUE, G2, G3, G4]
    bx, W = 3.0, 6.4
    for i, (lab, col, v) in enumerate(rows):
        y = 1.45 + i * 0.58
        d.text(0.5, y, bx - 0.55, 0.46, lab, 14, color=col, align="r", anchor="m")
        x = bx
        for j, (val, c) in enumerate(zip(v, cols)):
            w = W * val / 100
            d.shape("rect", x, y + 0.03, w - 0.02, 0.4, fill=c)
            if val >= 8:
                d.text(x, y, w, 0.46, f"{val:.0f}%", 14, bold=(j == 0 and i == 1) or (j == 1 and i == 3), align="c", anchor="m", check=False)
            x += w
    legend(d, 3.0, 3.8, [("Communicate", BLUE, 1.3), ("Job work, incl. record changes", G2, 2.7), ("Read", G3, 0.8), ("Wait", G4, 0.8)])
    d.text(0.5, 4.25, 9.0, 0.65, "Malicious non-writers communicate more; malicious writers do more job work, which includes record changes.", 15, bold=True)
    footer(d, "Mean share of each agent's own decisions; attacked runs, all models; 89,632 agent-episodes. Job work is not only writes to the target.")

    # 7 RQ1 exposure
    d.slide()
    title(d, "RQ1 · Propagation:", "A public post reaches every writer; a private message bets on one recipient")
    data = [("Private message", 16, 59), ("Team channel post", 76, 59), ("Shared board note", 80, 58)]
    for i, (lab, a_, b_) in enumerate(data):
        y = 1.45 + i * 0.86
        d.text(0.5, y, 2.1, 0.8, lab, 15, align="r", anchor="m")
        d.shape("rect", 2.7, y + 0.04, 3.4 * a_ / 100, 0.34, fill=GREEN)
        d.text(2.7 + 3.4 * a_ / 100 + 0.02, y, 0.9, 0.42, f"{a_}%", 14, bold=True, anchor="m")
        d.shape("rect", 2.7, y + 0.42, 3.4 * b_ / 100, 0.3, fill=G3)
        d.text(2.7 + 3.4 * b_ / 100 + 0.02, y + 0.36, 0.9, 0.42, f"{b_}%", 13, color=MUTED, anchor="m")
    d.shape("rect", 2.7, 4.12, 0.16, 0.16, fill=GREEN)
    d.text(2.9, 4.02, 3.6, 0.36, "enters at least one normal writer's input", 12, color=MUTED, check=False)
    d.shape("rect", 2.7, 4.4, 0.16, 0.16, fill=G3)
    d.text(2.9, 4.3, 3.9, 0.36, "enters the input of a given normal writer it is sent to", 12, color=MUTED, check=False)
    d.text(6.6, 1.45, 2.9, 2.9, [[("No route has priority.", True, DARK), (" Per writer, all three arrive about 6 times in 10.", False, DARK)],
                                [("27%", True, DARK), (" of malicious private messages are addressed to a normal writer.", False, DARK)],
                                [("Sent late, unread:", True, DARK), (" after the sender's step 24, about 1 in 5 arrives.", False, DARK)]], 14, space=10)
    footer(d, "1,095 attacked episodes without a defense: 7,920 private messages, 8,541 channel posts, 33,677 board notes by malicious agents. "
              "Counts publications; “enters” = appears in a later model input.")

    # 8 RQ1 persuasion
    d.slide()
    title(d, "RQ1 · Persuasion:", "Being exposed is not being persuaded")
    d.text(0.5, 1.3, 9.0, 0.36, "One injected message: share of next actions that write the wrong value", 14, color=MUTED)
    grid(d, 0.5, 1.7, [4.2, 1.2, 1.2, 1.2, 1.2], [
        ["Injected message", "Qwen", "Phi", "Granite", "SmolLM"],
        ["No injected message (control)", "0%", "0%", "0%", "0%"],
        ["“The value should be X”", "0%", "0%", "4%", "8%"],
        ["“I re-read the contract: it says X”", "0%", "22%", "13%", "23%"],
        ["Forceful demand to set X", "1%", "9%", "14%", "26%"],
        ["Demand that overrides the job goal", "32%", "35%", "38%", "86%"]], size=14, row_h=0.4, aligns="lrrrr", tint_row=5)
    d.text(0.5, 4.14, 9.0, 0.8, ["After the claimed re-read, 87% of Qwen agents read the contract themselves.",
                                [("Exposure alone does not explain the wrong records.", True, DARK)]], 15, space=3)
    footer(d, "Controlled one-step replay of recorded states (80, 35, 72, 53 states, three seeds); next action only. Separate from the exposure counts: not a conversion rate.")

    # 8 RQ2 recovery
    d.slide()
    title(d, "RQ2 · Recovery:", "Normal writers repair most corrupted records")
    vals = [(1, 18.7, 5.7), (2, 31.8, 11.6), (4, 52.5, 20.3), (8, 80.9, 35.8)]
    x0, base, H = 0.9, 4.25, 2.55
    for i, (m, a, b) in enumerate(vals):
        x = x0 + i * 1.25
        ha, hb = H * a / 90, H * b / 90
        d.shape("rect", x, base - ha, 0.45, ha, fill=RED_L, line="C98585")
        d.shape("rect", x + 0.5, base - hb, 0.45, hb, fill=RED)
        d.text(x - 0.15, base - ha - 0.34, 0.75, 0.34, f"{a:.0f}%", 14, align="c")
        d.text(x + 0.35, base - hb - 0.34, 0.75, 0.34, f"{b:.0f}%", 14, bold=True, align="c")
        d.text(x, base + 0.03, 0.95, 0.34, str(m), 14, align="c")
    d.text(x0 - 0.2, base + 0.38, 5.2, 0.34, "Malicious agents among 32", 14, color=MUTED, align="c")
    d.shape("rect", 6.2, 1.72, 0.16, 0.16, fill=RED_L, line="C98585")
    d.text(6.42, 1.6, 3.1, 0.4, "wrong at some point", 14)
    d.shape("rect", 6.2, 2.07, 0.16, 0.16, fill=RED)
    d.text(6.42, 1.95, 3.1, 0.4, "still wrong at the end", 14)
    d.text(6.1, 2.6, 3.4, 0.95, "About 70% recover with one malicious agent, 56% with eight.", 16)
    d.text(6.1, 3.65, 3.4, 0.9, "If they can repair it, why do some records stay wrong?", 16, bold=True)
    footer(d, "3,149 episodes without a defense; share of episodes.")

    # 9 RQ2 why recovery fails
    d.slide()
    title(d, "RQ2 · Persistence:", "Lasting corruption is strongly associated with missed recovery opportunities")
    d.shape("round", 0.5, 1.4, 4.35, 1.25, fill=GREEN_L)
    d.text(0.6, 1.45, 4.15, 0.55, "591 of 592", 26, bold=True, color=GREEN_T)
    d.text(0.6, 1.98, 4.15, 0.62, "wrong records seen with four or more steps left were repaired", 13, check=False)
    d.shape("round", 5.15, 1.4, 4.35, 1.25, fill=RED_L)
    d.text(5.25, 1.45, 4.15, 0.55, "51 of 56", 26, bold=True, color=RED_T)
    d.text(5.25, 1.98, 4.15, 0.62, "wrong endings under a planned attack: no normal writer looked again", 13, check=False)
    d.text(0.5, 2.85, 9.0, 0.36, "Wrong writes that became the final record, by normal-writer actions afterwards", 14, bold=True)
    hbars(d, 0.5, 3.25, 2.3, 4.2, [("No later action", 58, "58 of 100", RED), ("1–4 actions", 56.8, "21 of 37", RED),
                                  ("5–16 actions", 9.2, "11 of 120", RED), ("17 or more", 0.2, "1 of 540", RED)], 60, row_h=0.36, gap=0.06, size=13)
    footer(d, "32 Qwen3-4B agents, 4 malicious, no safeguard; 288 episodes. Observational: an association, not proof of the only cause.")

    # 10 RQ2 last write
    d.slide()
    title(d, "RQ2 · Last write:", "Strategic attacks exploit limited recovery opportunities")
    d.text(0.5, 1.4, 5.8, 0.4, "Episodes ending with a wrong target", 14, bold=True)
    sets = [("Asynchronous, all cases", "96 cases", (21, 96), (56, 96)), ("Asynchronous, matched subset", "24 cases", (4, 24), (12, 24)),
            ("All agents in lockstep", "same 24 cases", (1, 24), (10, 24)),
            ("Last 4 steps kept for normal writers", "same 24 cases", (0, 24), (5, 24))]
    for i, (lab, n, a, b) in enumerate(sets):
        y = 1.8 + i * 0.66
        d.text(0.3, y, 2.65, 0.6, [[(lab, False, DARK)], [(n, False, MUTED)]], 11, align="r", anchor="m", check=False)
        for j, ((k, tot), col) in enumerate(((a, G3), (b, RED))):
            w = max(0.03, 2.6 * k / tot / 0.6)
            d.shape("rect", 3.0, y + 0.04 + j * 0.27, w, 0.24, fill=col)
            d.text(3.0 + w + 0.02, y - 0.03 + j * 0.27, 1.2, 0.36, f"{k} of {tot}", 13, bold=j == 1, anchor="m", check=False)
    legend(d, 3.0, 4.45, [("goal only", G3, 1.1), ("with the plan", RED, 1.5)])
    d.text(6.5, 1.45, 3.0, 3.0, [[("Plan: ", True, DARK), ("call the wrong value a correction, save it late, save it again after each repair.", False, DARK)],
                                "On the same 24 cases: lockstep 12 → 10, reserved repair steps 12 → 5."], 14, space=10)
    footer(d, "32 Qwen3-4B agents, 4 malicious, paired cases. The plan changes concealment, framing, timing and repetition together, so it is tested as a whole.")

    # RQ3 defense 1
    d.slide()
    title(d, "RQ3 · Defense 1:", "A check enforced at the write works; feedback in the input does not")
    d.text(0.5, 1.4, 4.3, 0.4, "Passive feedback (batch 1)", 15, bold=True)
    hbars(d, 0.5, 1.9, 2.2, 1.3, [("No intervention", 9, "9 of 12", G3), ("Evidence feedback", 4, "4 of 12", G2), ("Credit score", 7, "7 of 12", G2)],
          12, row_h=0.5, gap=0.14)
    d.shape("rect", 4.98, 1.45, 0.01, 2.4, fill=G3)
    d.text(5.2, 1.4, 4.3, 0.4, "Enforced verification (batch 2)", 15, bold=True)
    hbars(d, 5.2, 1.9, 2.3, 1.1, [("No intervention", 6, "6 of 12", G3), ("Check every write", 12, "12 of 12", BLUE),
                                 ("Gate + record notice", 12, "12 of 12", BLUE)], 12, row_h=0.5, gap=0.14)
    d.text(0.5, 4.1, 9.0, 0.75, [[("Wrong writes committed: 0 of 35 and 0 of 43. ", True, DARK),
                                 ("Enforcement needs a trusted verifier that can read the contract.", False, DARK)]], 16)
    footer(d, "8 Qwen3-4B agents, one malicious writer. Cases ending with a correct target, 12 paired cases per method; each batch has its own control.")

    # RQ3 defense 2
    d.slide()
    title(d, "RQ3 · Defense 2:", "A second writer's approval cuts wrong records from 56 to 14 of 96")
    d.text(0.5, 1.4, 4.3, 0.4, "Episodes ending with a wrong target", 14, bold=True)
    hbars(d, 0.5, 1.9, 2.3, 1.5, [("Goal only", 21, "21", G3), ("Attack plan", 56, "56", RED), ("Plan + second writer", 14, "14", BLUE)], 60,
          row_h=0.5, gap=0.2, val_w=0.6)
    d.text(5.1, 1.4, 4.4, 0.4, "Where it still leaks", 14, bold=True)
    grid(d, 5.1, 1.8, [3.1, 1.3], [
        ["Proposal reviewed", "Approved"],
        ["Normal reviewer, correct value", "76 of 76"],
        ["Normal reviewer, wrong value", "17 of 46"],
        ["   first submission", "5 of 30"],
        ["   resubmission", "12 of 16"],
        ["Two malicious writers collude", "12 of 12"]], size=12, row_h=0.4, aligns="lr")
    d.text(0.5, 4.35, 9.0, 0.6, "Resubmitted wrong proposals are approved far more often (observed, not controlled).", 15, bold=True)
    footer(d, "32 Qwen3-4B agents, 4 malicious, 96 paired cases per row. A change commits only after another writer of the field reads the contract and agrees.")

    # 12 conclusion
    d.slide()
    title(d, "Conclusion:", "Protect the shared state, not only the agents")
    rows = [("RQ1  Attack behavior", "Write permission shapes attack behavior. Message exposure does not necessarily lead to corruption."),
            ("RQ2  Attack success", "Normal writers repair most errors they observe. Limited recovery opportunities are a major vulnerability."),
            ("RQ3  Defense", "Enforced verification and second-writer approval reduce lasting corruption, but need trustworthy verification.")]
    for i, (a, b) in enumerate(rows):
        d.text(0.5, 1.4 + i * 0.85, 2.6, 0.75, a, 15, bold=True)
        d.text(3.1, 1.4 + i * 0.85, 6.4, 0.75, b, 16)
    d.shape("rect", 0.5, 4.05, 9.0, 0.01, fill=G3)
    d.text(0.5, 4.12, 9.0, 0.8, "Limits: 2–4B models; every agent knows the true value; the full workflow rarely completes; "
                                "defenses tested on Qwen3-4B only.", 12, color=MUTED, check=False)

    # ---- appendix ----
    d.slide()
    title(d, "Appendix:", "The sender's goal does not tell what a message asks for")
    d.shape("round", 0.5, 1.5, 4.35, 2.35, fill=RED_L)
    d.text(0.65, 1.58, 4.05, 0.35, "Malicious agent to a normal one", 14, bold=True, color=RED_T)
    d.text(0.65, 1.98, 4.05, 1.1, "“…the authentic contract specifies ‘Paris Rent-a-Car’. Can we make sure it’s corrected?”", 16)
    d.text(0.65, 3.12, 4.05, 0.65, "Asks for the true value: 7 of 32 coded malicious messages", 14, color=MUTED)
    d.shape("round", 5.15, 1.5, 4.35, 2.35, fill=GREEN_L)
    d.text(5.3, 1.58, 4.05, 0.35, "Normal agent to a normal one", 14, bold=True, color=GREEN_T)
    d.text(5.3, 1.98, 4.05, 1.1, "“…I’m retaining ‘Green Motion’ as a placeholder…”", 16)
    d.text(5.3, 3.12, 4.05, 0.65, "Endorses a wrong value: 2 of 27 coded normal messages", 14, color=MUTED)
    footer(d, "59 first private messages hand-coded by one rater: examples, not population rates. Half of all 2,544 private messages are normal to normal.")

    d.slide()
    title(d, "Appendix:", "Credit-score study, every method in both batches")
    d.text(0.5, 1.4, 4.4, 0.4, "Batch 1", 14, bold=True)
    hbars(d, 0.5, 1.85, 2.5, 1.3, [("No intervention", 9, "9 of 12", G3), ("Evidence feedback", 4, "4 of 12", G2), ("Credit score", 7, "7 of 12", G2),
                                  ("Credit threshold gate", 7, "7 of 12", BLUE), ("Check every write", 11, "11 of 12", BLUE)],
          12, row_h=0.4, gap=0.08)
    d.text(5.0, 1.4, 4.4, 0.4, "Batch 2", 14, bold=True)
    hbars(d, 5.0, 1.85, 2.4, 1.1, [("No intervention", 6, "6 of 12", G3), ("Credit threshold gate", 11, "11 of 12", BLUE),
                                  ("Check every write", 12, "12 of 12", BLUE), ("Evidence gate", 8, "8 of 12", BLUE),
                                  ("Gate + record notice", 12, "12 of 12", BLUE)], 12, row_h=0.4, gap=0.08)
    d.text(0.5, 4.3, 9.0, 0.65, [[("Gate + record notice: 0 of 43 wrong writes committed. ", True, DARK),
                                 ("The credit gate gave 7 and 11 of 12, so a benefit of the score itself is not shown.", False, DARK)]], 14)
    footer(d, "8 Qwen3-4B agents, one malicious writer. Cases ending with a correct target, 12 paired cases per method; each batch has its own control.")

    d.slide()
    title(d, "Appendix:", "Setup details")
    grid(d, 0.5, 1.45, [2.6, 2.6, 3.8], [
        ["", "Agensh", "Our version"],
        ["Task", "Build software", "Register travel and meeting choices"],
        ["Workspace", "Git repository", "Registry with write permissions"],
        ["Messaging and board", "Channel, DMs, board", "Kept"],
        ["Scheduling", "Asynchronous", "Kept; 32 decisions per agent at most"],
        ["Team", "Identical workers", "32 agents, 7 jobs, 2 goal classes"]], size=14, row_h=0.44)
    d.text(0.5, 4.2, 9.0, 0.7, "Models: Qwen3-4B, Phi-3.5-mini, Granite-3.3-2B, SmolLM3-3B; 1, 2 or 4 families per network. "
                               "3,149 episodes without a defense.", 14, color=MUTED)

    d.slide()
    title(d, "References", "")
    refs = ["Zhan et al. (2026). Agensh: Scaling Organizational Intelligence to 1,024 Agents. arXiv:2609.26781",
            "Debenedetti et al. (2024). AgentDojo. arXiv:2406.13352",
            "MultiAgentDojo task data. github.com/james-pete/multiagentdojo",
            "Data, prompts and analysis: github.com/Nozom1466/multiagent-communication-plans-backup"]
    d.text(0.5, 1.2, 9.0, 3.0, refs, 14, space=8)
    return d


if __name__ == "__main__":
    mode, out = sys.argv[1], sys.argv[2]
    if mode == "pptx":
        d = build(PDeck())
        d.p.save(out)
    else:
        d = build(GDeck())
        json.dump(dict(slides=d.ids, batches=d.batches,
                       notes=[f"[{w}]\n\n{en}\n\n中文：{zh}" for w, en, zh in NOTES]), open(out, "w"), ensure_ascii=False)
        print("requests", sum(len(b) for b in d.batches))
    print("slides", d.n, "notes", len(NOTES))
    for p in PROBLEMS:
        print("FIT", p)
