"""Build a single self-contained HTML presentation from project_slides.pdf.

Each page is a high-resolution image of the PDF page (so it looks exactly like the deck),
with the PDF's hyperlinks kept as clickable areas and the Chinese speaker notes attached.
Keys: ← → / space to move, N notes, G overview, F fullscreen, Home/End.
"""
import base64, html, io, json, subprocess, tempfile
from pathlib import Path
from PIL import Image
from pypdf import PdfReader
from notes_zh import NOTES

HERE = Path(__file__).resolve().parent
PDF = HERE / "project_slides.pdf"
OUT = HERE / "project_slides.html"

reader = PdfReader(str(PDF))
W = float(reader.pages[0].mediabox.width)
H = float(reader.pages[0].mediabox.height)

slides = []
with tempfile.TemporaryDirectory() as td:
    subprocess.run(["pdftoppm", "-r", "190", "-png", str(PDF), f"{td}/p"], check=True)
    pngs = sorted(Path(td).glob("p-*.png"))
    assert len(pngs) == len(reader.pages) == len(NOTES)
    for i, (png, page, note) in enumerate(zip(pngs, reader.pages, NOTES)):
        buf = io.BytesIO()
        Image.open(png).convert("RGB").save(buf, "WEBP", quality=90, method=6)
        links = []
        for a in page.get("/Annots") or []:
            a = a.get_object()
            uri = a.get("/A", {}).get("/URI") if a.get("/Subtype") == "/Link" else None
            if uri:
                x1, y1, x2, y2 = [float(v) for v in a["/Rect"]]
                links.append(dict(url=str(uri), l=x1 / W * 100, t=(H - y2) / H * 100,
                                  w=(x2 - x1) / W * 100, h=(y2 - y1) / H * 100))
        slides.append(dict(img="data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode(),
                           links=links, speaker=note["speaker"], sec=note["sec"], say=note["say"],
                           detail=note["detail"], title=note["title"]))

data = json.dumps(slides, ensure_ascii=False)
page = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>How Malicious Agents Influence Multi-Agent Networks</title>
<style>
  :root { --bar: 44px; --notes: 0px; }
  * { box-sizing: border-box; }
  html, body { margin: 0; height: 100%; background: #F3F4F6; color: #1F2937;
               font-family: Arial, "Liberation Sans", "PingFang SC", "Microsoft YaHei", sans-serif; }
  body.notes { --notes: 260px; }
  #stage { position: fixed; inset: 0 0 calc(var(--bar) + var(--notes)) 0; display: flex;
           align-items: center; justify-content: center; padding: 16px; }
  #slide { position: relative; background: #fff; border: 1px solid #E5E7EB; aspect-ratio: __AR__;
           width: min(100%, calc((100vh - var(--bar) - var(--notes) - 32px) * __ARN__)); }
  #slide img { display: block; width: 100%; height: 100%; user-select: none; }
  #slide a { position: absolute; display: block; }
  #slide a:hover { background: rgba(63, 110, 156, 0.12); }
  #bar { position: fixed; left: 0; right: 0; bottom: var(--notes); height: var(--bar); display: flex;
         align-items: center; gap: 8px; padding: 0 14px; background: #fff; border-top: 1px solid #E5E7EB; font-size: 14px; }
  #bar button { font: inherit; border: 1px solid #D1D5DB; background: #fff; color: #374151; padding: 5px 10px;
                border-radius: 6px; cursor: pointer; }
  #bar button:hover { background: #F3F4F6; }
  #count { min-width: 64px; text-align: center; color: #6B7280; }
  #prog { flex: 1; height: 4px; background: #E5E7EB; border-radius: 2px; overflow: hidden; }
  #prog div { height: 100%; background: #8FB3D6; width: 0; }
  #help { color: #9CA3AF; font-size: 12px; }
  #notes { position: fixed; left: 0; right: 0; bottom: 0; height: var(--notes); overflow: auto; background: #fff;
           border-top: 1px solid #E5E7EB; padding: 12px 20px; font-size: 15px; line-height: 1.6; display: none; }
  body.notes #notes { display: block; }
  #notes .who { color: #6B7280; font-size: 13px; margin-bottom: 4px; }
  #notes .say { color: #1F2937; }
  #notes details { margin-top: 8px; color: #4B5563; font-size: 14px; }
  #grid { position: fixed; inset: 0; background: rgba(243, 244, 246, 0.98); overflow: auto; padding: 24px;
          display: none; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 16px; align-content: start; }
  body.grid #grid { display: grid; }
  #grid figure { margin: 0; cursor: pointer; background: #fff; border: 1px solid #E5E7EB; }
  #grid figure.cur { outline: 2px solid #8FB3D6; }
  #grid img { width: 100%; display: block; }
  #grid figcaption { font-size: 12px; color: #6B7280; padding: 4px 8px; }
  @media print {
    #bar, #notes, #grid { display: none !important; }
    #stage { position: static; display: block; padding: 0; }
    #slide { width: 100%; border: 0; page-break-after: always; }
  }
</style>
</head>
<body>
<div id="stage"><div id="slide"><img id="img" alt=""></div></div>
<div id="bar">
  <button id="prev" title="Previous (←)">‹</button>
  <span id="count"></span>
  <button id="next" title="Next (→)">›</button>
  <div id="prog"><div></div></div>
  <button id="tnotes" title="Speaker notes (N)">讲稿</button>
  <button id="tgrid" title="Overview (G)">Overview</button>
  <button id="tfull" title="Fullscreen (F)">Fullscreen</button>
  <span id="help">← → · N · G · F</span>
</div>
<div id="notes"></div>
<div id="grid"></div>
<script>
const S = __DATA__;
let i = 0;
const slide = document.getElementById('slide'), img = document.getElementById('img');
const esc = s => s.replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function show(n) {
  i = Math.max(0, Math.min(S.length - 1, n));
  const s = S[i];
  img.src = s.img; img.alt = 'Slide ' + (i + 1);
  slide.querySelectorAll('a').forEach(a => a.remove());
  for (const L of s.links) {
    const a = document.createElement('a');
    a.href = L.url; a.target = '_blank'; a.rel = 'noopener'; a.title = L.url;
    Object.assign(a.style, {left: L.l + '%', top: L.t + '%', width: L.w + '%', height: L.h + '%'});
    slide.appendChild(a);
  }
  document.getElementById('count').textContent = (i + 1) + ' / ' + S.length;
  document.querySelector('#prog div').style.width = ((i + 1) / S.length * 100) + '%';
  document.getElementById('notes').innerHTML =
    '<div class="who">第 ' + (i + 1) + ' 页 · ' + esc(s.speaker) + (s.sec ? ' · 约 ' + s.sec + ' 秒' : '') + '</div>' +
    '<div class="say">' + esc(s.say) + '</div>' +
    '<details><summary>备查说明（不必念）</summary>' + esc(s.detail) + '</details>';
  document.querySelectorAll('#grid figure').forEach((f, k) => f.classList.toggle('cur', k === i));
  if (location.hash !== '#' + (i + 1)) history.replaceState(null, '', '#' + (i + 1));
}
const grid = document.getElementById('grid');
S.forEach((s, k) => {
  const f = document.createElement('figure');
  f.innerHTML = '<img loading="lazy" src="' + s.img + '"><figcaption>' + (k + 1) + ' · ' + esc(s.title) + '</figcaption>';
  f.onclick = () => { document.body.classList.remove('grid'); show(k); };
  grid.appendChild(f);
});
const toggle = c => document.body.classList.toggle(c);
const full = () => document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen();
document.getElementById('prev').onclick = () => show(i - 1);
document.getElementById('next').onclick = () => show(i + 1);
document.getElementById('tnotes').onclick = () => toggle('notes');
document.getElementById('tgrid').onclick = () => toggle('grid');
document.getElementById('tfull').onclick = full;
img.onclick = e => { const r = img.getBoundingClientRect(); show(e.clientX - r.left < r.width / 3 ? i - 1 : i + 1); };
document.addEventListener('keydown', e => {
  if (e.metaKey || e.ctrlKey || e.altKey) return;
  const k = e.key;
  if (['ArrowRight', 'PageDown', ' ', 'Enter'].includes(k)) { e.preventDefault(); show(i + 1); }
  else if (['ArrowLeft', 'PageUp', 'Backspace'].includes(k)) { e.preventDefault(); show(i - 1); }
  else if (k === 'Home') show(0);
  else if (k === 'End') show(S.length - 1);
  else if (k === 'n' || k === 'N') toggle('notes');
  else if (k === 'g' || k === 'G') toggle('grid');
  else if (k === 'f' || k === 'F') full();
  else if (k === 'Escape') document.body.classList.remove('grid');
});
window.addEventListener('hashchange', () => { const n = parseInt(location.hash.slice(1)); if (n) show(n - 1); });
show((parseInt(location.hash.slice(1)) || 1) - 1);
</script>
</body>
</html>
"""
page = page.replace("__AR__", f"{W:.3f} / {H:.3f}").replace("__ARN__", f"{W / H:.5f}").replace("__DATA__", data)
OUT.write_text(page, encoding="utf-8")
print(OUT, f"{OUT.stat().st_size / 1e6:.1f} MB", len(slides), "slides")
