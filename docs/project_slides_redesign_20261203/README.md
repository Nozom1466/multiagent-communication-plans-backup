# Whole-project slides, redesigned (December 3)

This deck replaces the rejected December 3 version. It follows [SLIDES_REDESIGN_HANDOFF_ZH.md](../SLIDES_REDESIGN_HANDOFF_ZH.md).

- [Slides (PDF)](project_slides.pdf) · [Editable PowerPoint with Chinese speaker notes](project_slides.pptx) · [Chinese speaking script](speaker_notes_zh.md)
- Root copies: [`slides.pdf`](../../slides.pdf), [`project_slides.pptx`](../../project_slides.pptx), [`project_speaker_notes_zh.md`](../../project_speaker_notes_zh.md)
- 30 pages (29 talk pages and 1 reference page). The spoken part of the script is about 10 minutes for three speakers. Each page also has optional background notes.

## Structure

| Pages | Content |
|---|---|
| 1–2 | Title page; motivation with cited sources; four research questions |
| 3–5 | Microsoft Agensh: research question, three shared services, asynchronous loop (redrawn from Figs. 2–4) |
| 6–7 | Dataset: what we kept and what we changed; Paris running example (TR1-w00) with the seven workflow steps |
| 8 | Diagram of the 32-agent network: normal (green) and malicious (red) agents, channel and board links, DM examples, business registry |
| 9–10 | Setting 1: model composition (all 15 compositions; empty rows mark those without data). Setting 2: malicious count 0/1/2/4/8 |
| 11–15 | Agent input (real log), exact goal prompts, tools and permissions, real outputs, the four ways an output reaches others |
| 16–17 | Definition of “blocked”; overall result |
| 18–24 | Findings 1–5: action profiles, reach by route, a real case, four message directions with examples, next action after a block, recovery and model/K |
| 25–28 | Each defense is derived from a finding; method; 32-agent and 8-agent results, kept separate |
| 29–30 | Conclusion and open gaps; references |

## Data and limits

All numbers come from `../project_slides_20261203/data/` (see its [EVIDENCE.md](../project_slides_20261203/EVIDENCE.md)). New derived figures:

- **Finding 1** (`agents.csv.gz`): mean share of each agent's own decisions, attacked runs only (m ≥ 1), split by goal class and target-write permission.
- **Finding 5, left** (`episodes.csv`): episodes whose target was ever wrong, compared with episodes still wrong at the end, for 3,149 undefended episodes.

The K = 3 compositions and the Granite + SmolLM composition have no accepted runs, so the slides show them as missing. The 32-agent and 8-agent safeguard experiments are separate cohorts. The case study shows timing and does not show causation. Message-purpose coding is a single-rater qualitative sample.

The PPTX specifies Arial. This PDF was rendered on Linux with Liberation Sans, which has the same metrics as Arial.

## Rebuild

```bash
python3 charts.py      # figures/*.png from ../project_slides_20261203/data
python3 build.py       # project_slides.pptx (notes from notes_zh.py + say_zh.py)
python3 make_script.py # speaker_notes_zh.md
soffice --headless --convert-to pdf project_slides.pptx
```
