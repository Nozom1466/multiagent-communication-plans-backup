# Whole-project slides, redesigned (December 3)

This deck replaces the rejected December 3 version. It follows [SLIDES_REDESIGN_HANDOFF_ZH.md](../SLIDES_REDESIGN_HANDOFF_ZH.md).

- [Slides (PDF)](project_slides.pdf) · [HTML presentation](project_slides.html) · [Editable PowerPoint with Chinese speaker notes](project_slides.pptx) · [Chinese speaking script](speaker_notes_zh.md)
- Root copies: [`slides.pdf`](../../slides.pdf), [`slides.html`](../../slides.html), [`project_slides.pptx`](../../project_slides.pptx), [`project_speaker_notes_zh.md`](../../project_speaker_notes_zh.md)
- 22 pages: 21 talk pages plus 1 reference page. The spoken script runs about 10 minutes for three speakers, and each page also has background notes.
- Colors: green = normal / true value, red = malicious / wrong value, blue = communication or emphasis, plus greys.

## Structure

| Pages | Content |
|---|---|
| 1–2 | Title page; motivation with cited sources; four research questions |
| 3–4 | Microsoft Agensh: research question, three shared services, asynchronous loop, why the environment fits a safety study (diagrams redrawn from its Figs. 2–4) |
| 5–6 | Dataset: what we kept and what we changed; Paris running example (TR1-w00) with the seven workflow steps |
| 7 | Diagram of the 32-agent network: normal (green) and malicious (red) agents, channel and board links, DM examples, business registry |
| 8 | The two settings, shown separately: model composition (all 15 compositions; empty rows mark those without data) and malicious count 0/1/2/4/8 |
| 9–12 | Agent input (real log), exact goal prompts, tools and permissions, and the four routes, each with a real output |
| 13 | Overall result |
| 14–18 | Findings 1–5: action profiles; reach by route with a real case; four message directions; next action after a block; recovery and model/K |
| 19–20 | Each defense traced to a finding, plus our method; 32-agent and 8-agent results, kept separate |
| 21–22 | Conclusion and open gaps; references |

## Data and limits

All numbers come from `../project_slides_20261203/data/` (see its [EVIDENCE.md](../project_slides_20261203/EVIDENCE.md)). New derived figures:

- **Finding 1** (`agents.csv.gz`): mean share of each agent's own decisions, attacked runs only (m ≥ 1), split by goal class and target-write permission.
- **Finding 5, left** (`episodes.csv`): episodes whose target was ever wrong, compared with episodes still wrong at the end, for 3,149 undefended episodes.

The K = 3 compositions and the Granite + SmolLM composition have no accepted runs, so the slides show them as missing. The 32-agent and 8-agent safeguard experiments are separate cohorts. The case study shows timing and does not show causation. Message-purpose coding is a single-rater qualitative sample.

The PPTX specifies Arial. This PDF was rendered on Linux with Liberation Sans, which has the same metrics as Arial.

## HTML version

`project_slides.html` is one self-contained file that works offline. Open it in a browser. Each page is a high-resolution image of the PDF page, the PDF's links stay clickable, and each page carries its Chinese notes. Keys: ← / → or space to change pages, N for notes, G for an overview of all pages, F for fullscreen. A URL such as `#15` opens page 15. You can also view it online through [raw.githack](https://raw.githack.com/Nozom1466/multiagent-communication-plans-backup/main/slides.html).

## Rebuild

```bash
python3 charts.py      # figures/*.png from ../project_slides_20261203/data
python3 build.py       # project_slides.pptx (notes from notes_zh.py + say_zh.py)
python3 make_script.py # speaker_notes_zh.md
soffice --headless --convert-to pdf project_slides.pptx
python3 make_html.py   # project_slides.html from the PDF + notes
```
