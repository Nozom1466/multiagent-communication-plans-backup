"""Small drawing helpers for python-pptx: no shadows, no arrows, one corner radius, Arial."""
import math
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.oxml.ns import qn
from lxml import etree

FONT = "Arial"
DARK = "1F2937"; BODY = "374151"; MUTED = "6B7280"; LIGHT = "9CA3AF"; LINE = "D1D5DB"
# Restrained palette: green = normal / true value, red = malicious / wrong value,
# blue = communication and emphasis, plus greys. No other hues.
GREEN = "8DC5A0"; GREEN_D = "3F7F55"; GREEN_L = "EEF6F0"
RED = "E3A0A0"; RED_D = "A94444"; RED_L = "FAEEEE"
BLUE = "8FB3D6"; BLUE_D = "4F7BA8"; BLUE_L = "EDF3F9"
GREY = "D1D5DB"; GREY_L = "F3F4F6"; GREY_M = "9CA3AF"; GREY_D = "6B7280"
LINK = "3F6E9C"
RADIUS = 0.09  # inches, identical corner radius everywhere

SW, SH = 13.333, 7.5


def rgb(h):
    return RGBColor.from_string(h)


def _clean(shape):
    el = shape._element
    st = el.find(qn("p:style"))
    if st is not None:
        el.remove(st)
    spPr = el.find(qn("p:spPr"))
    if spPr is not None and spPr.find(qn("a:effectLst")) is None:
        # effectLst must come after fill/ln; appending is valid order for our usage
        etree.SubElement(spPr, qn("a:effectLst"))


def new_prs():
    prs = Presentation()
    prs.slide_width = Inches(SW)
    prs.slide_height = Inches(SH)
    return prs


def blank(prs):
    return prs.slides.add_slide(prs.slide_layouts[6])


def _apply_run(r, size, color, bold, italic, link=None):
    f = r.font
    f.name = FONT
    f.size = Pt(size)
    f.bold = bold
    f.italic = italic
    f.color.rgb = rgb(color)
    rPr = r._r.get_or_add_rPr()
    for tag in ("a:latin", "a:ea", "a:cs"):
        e = rPr.find(qn(tag))
        if e is None:
            e = etree.SubElement(rPr, qn(tag))
        e.set("typeface", FONT)
    if link:
        r.hyperlink.address = link
        f.color.rgb = rgb(LINK)
        f.underline = True


def text(slide, x, y, w, h, paras, size=14, color=BODY, bold=False, italic=False,
         align="l", anchor="t", spacing=1.0, space_after=0, wrap=True):
    """paras: str | list of paragraphs; paragraph: str | list of runs (text, {opts})."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = wrap
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = {"t": MSO_ANCHOR.TOP, "m": MSO_ANCHOR.MIDDLE, "b": MSO_ANCHOR.BOTTOM}[anchor]
    if isinstance(paras, str):
        paras = [paras]
    for i, p in enumerate(paras):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = {"l": PP_ALIGN.LEFT, "c": PP_ALIGN.CENTER, "r": PP_ALIGN.RIGHT}[align]
        para.line_spacing = spacing
        para.space_after = Pt(space_after)
        runs = [(p, {})] if isinstance(p, str) else p
        for t, o in runs:
            r = para.add_run()
            r.text = t
            _apply_run(r, o.get("size", size), o.get("color", color), o.get("bold", bold),
                       o.get("italic", italic), o.get("link"))
    _clean(tb)
    return tb


def box(slide, x, y, w, h, fill=None, line=None, lw=1.0, rounded=True, dash=False):
    shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE,
                                 Inches(x), Inches(y), Inches(w), Inches(h))
    _clean(shp)
    if rounded:
        shp.adjustments[0] = min(0.5, RADIUS / max(min(w, h), 1e-3))
    if fill:
        shp.fill.solid(); shp.fill.fore_color.rgb = rgb(fill)
    else:
        shp.fill.background()
    if line:
        shp.line.color.rgb = rgb(line); shp.line.width = Pt(lw)
        if dash:
            from pptx.enum.dml import MSO_LINE
            shp.line.dash_style = MSO_LINE.DASH
    else:
        shp.line.fill.background()
    shp.text_frame.text = ""
    return shp


def boxtext(slide, x, y, w, h, paras, fill=None, line=None, lw=1.0, size=13, color=BODY, bold=False,
            align="c", anchor="m", pad=0.08, rounded=True, spacing=1.0):
    shp = box(slide, x, y, w, h, fill, line, lw, rounded)
    text(slide, x + pad, y + pad * 0.6, w - 2 * pad, h - 1.2 * pad, paras, size=size, color=color, bold=bold,
         align=align, anchor=anchor, spacing=spacing)
    return shp


def circle(slide, cx, cy, r, fill, line=None, lw=1.0):
    shp = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(cx - r), Inches(cy - r), Inches(2 * r), Inches(2 * r))
    _clean(shp)
    shp.fill.solid(); shp.fill.fore_color.rgb = rgb(fill)
    if line:
        shp.line.color.rgb = rgb(line); shp.line.width = Pt(lw)
    else:
        shp.line.fill.background()
    return shp


def node(slide, cx, cy, r, goal, lw=1.0):
    """goal: 'n' normal (green) or 'm' malicious (red)."""
    if goal == "m":
        return circle(slide, cx, cy, r, RED, RED_D, lw)
    return circle(slide, cx, cy, r, GREEN, GREEN_D, lw)


def line(slide, x1, y1, x2, y2, color=LINE, w=1.0, dash=False):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    _clean(c)
    c.line.color.rgb = rgb(color)
    c.line.width = Pt(w)
    if dash:
        from pptx.enum.dml import MSO_LINE
        c.line.dash_style = MSO_LINE.DASH
    return c


def picture(slide, path, x, y, w=None, h=None):
    kw = {}
    if w: kw["width"] = Inches(w)
    if h: kw["height"] = Inches(h)
    return slide.shapes.add_picture(str(path), Inches(x), Inches(y), **kw)


def title(slide, category, content, size=None):
    if size is None:
        n = len(category) + len(content) + 2
        size = 26 if n <= 58 else (23 if n <= 66 else 21)
    text(slide, 0.55, 0.36, 12.2, 0.75,
         [[(category + ": ", {"color": "4B5563"}), (content, {"color": DARK})]], size=size, bold=True)


def page_no(slide, n):
    text(slide, 12.3, 7.0, 0.6, 0.3, str(n), size=10, color=LIGHT, align="r")


def cite(slide, items, y=6.98, x=0.55, size=9.5):
    """items: list of (label, url) shown on one line at the bottom-left."""
    runs = []
    for i, (lab, url) in enumerate(items):
        if i:
            runs.append(("   ·   ", {"color": LIGHT}))
        runs.append((lab, {"link": url}) if url else (lab, {"color": MUTED}))
    text(slide, x, y, 11.6, 0.3, [runs], size=size)


def notes(slide, s):
    slide.notes_slide.notes_text_frame.text = s


def ring_positions(cx, cy, R, sizes, gap=1.3, start=-90):
    """Return list of (x, y, group_index) for nodes on a ring with gaps between groups."""
    total = sum(sizes) + gap * len(sizes)
    step = 360 / total
    pos = []
    a = start + step * gap / 2
    for g, n in enumerate(sizes):
        for _ in range(n):
            t = math.radians(a + step / 2)
            pos.append((cx + R * math.cos(t), cy + R * math.sin(t), g))
            a += step
        a += step * gap
    return pos
