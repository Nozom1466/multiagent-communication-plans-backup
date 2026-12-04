"""Crude local preview of deck.pptx (shapes, text boxes, tables) for layout checks. DejaVu stands in for Arial."""
import sys
from pptx import Presentation
from pptx.util import Emu
from pptx.enum.shapes import MSO_SHAPE_TYPE
from PIL import Image, ImageDraw, ImageFont
S = 150  # px per inch
def F(sz, b): return ImageFont.truetype("DejaVuSans-Bold.ttf" if b else "DejaVuSans.ttf", max(6, int(sz / 72 * S * 0.92)))
def col(c):
    try: return "#" + str(c.rgb)
    except Exception: return None
def draw_text(d, tf, x, y, w, h, anchor="t"):
    lines = []
    for p in tf.paragraphs:
        cur, cw = [], 0
        al = {None: "l", 1: "l", 2: "c", 3: "r"}.get(p.alignment and int(p.alignment), "l")
        sb = (p.space_before.pt if p.space_before else 0) / 72 * S
        first = True
        for r in p.runs:
            f = F(r.font.size.pt if r.font.size else 14, r.font.bold)
            for word in r.text.split(" "):
                ww = f.getlength(word + " ")
                if cw + ww > w - 0.1 * S and cur:
                    lines.append((cur, al, sb if first else 0)); first = False; cur, cw = [], 0
                cur.append((word + " ", f, col(r.font.color) or "#000")); cw += ww
        lines.append((cur, al, sb if first else 0))
    hs = [max([f.size for _, f, _ in l] or [12]) * 1.25 + sb for l, _, sb in lines]
    yy = y + 0.03 * S + (0 if anchor == "t" else (h - sum(hs)) / (2 if anchor == "m" else 1))
    for (l, al, sb), lh in zip(lines, hs):
        tw = sum(f.getlength(t) for t, f, _ in l)
        xx = x + 0.05 * S + (0 if al == "l" else (w - 0.1 * S - tw) / (2 if al == "c" else 1))
        for t, f, c in l:
            d.text((xx, yy + sb), t, font=f, fill=c); xx += f.getlength(t)
        yy += lh
    if sum(hs) > h + 4: d.rectangle([x, y, x + w, y + h], outline="#FF00FF")
p = Presentation(sys.argv[1]); out = sys.argv[2]
for i, s in enumerate(p.slides, 1):
    im = Image.new("RGB", (10 * S, int(5.625 * S)), "white"); d = ImageDraw.Draw(im)
    for sh in s.shapes:
        x, y, w, h = [v / 914400 * S for v in (sh.left, sh.top, sh.width, sh.height)]
        if sh.shape_type == MSO_SHAPE_TYPE.TABLE:
            yy = y
            for r in sh.table.rows:
                xx = x; rh = r.height / 914400 * S
                for j, c in enumerate(r.cells):
                    cw = sh.table.columns[j].width / 914400 * S
                    draw_text(d, c.text_frame, xx, yy, cw, rh, "m"); xx += cw
                yy += rh
            continue
        fill = line = None
        try:
            if sh.fill.type == 1: fill = "#" + str(sh.fill.fore_color.rgb)
        except Exception: pass
        try:
            if sh.line.fill.type == 1: line = "#" + str(sh.line.color.rgb)
        except Exception: pass
        if sh.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE:
            (d.ellipse if "OVAL" in str(sh.auto_shape_type) else d.rectangle)([x, y, x + w, y + h], fill=fill, outline=line, width=2)
        if sh.has_text_frame and sh.text_frame.text:
            a = {None: "t", 1: "t", 3: "m", 4: "b"}.get(sh.text_frame.vertical_anchor and int(sh.text_frame.vertical_anchor), "t")
            draw_text(d, sh.text_frame, x, y, w, h, a)
    im.save(f"{out}/p{i:02d}.png")
