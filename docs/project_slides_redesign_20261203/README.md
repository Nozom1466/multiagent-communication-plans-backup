# Whole-project slides, redesigned (December 3)

This deck replaces the rejected December 3 version. It follows [SLIDES_REDESIGN_HANDOFF_ZH.md](../SLIDES_REDESIGN_HANDOFF_ZH.md).

- [Slides (PDF)](project_slides.pdf) · [Editable PowerPoint with Chinese speaker notes](project_slides.pptx) · [Chinese speaking script](speaker_notes_zh.md)
- Root copies: [`slides.pdf`](../../slides.pdf), [`project_slides.pptx`](../../project_slides.pptx), [`project_speaker_notes_zh.md`](../../project_speaker_notes_zh.md)
- 21 pages: 20 talk pages plus 1 reference page. The spoken script runs about 10 minutes for three speakers, and each page also has background notes.
- Colors: green = normal / true value, red = malicious / wrong value, blue = communication or emphasis, plus greys.
- Every piece of text sits under a heading as short bullets. Wording is plain throughout. The example's target is "the restaurant", and agents are described as able or unable to edit it; the slides avoid internal terms such as "writer" or field letters.

## Structure

| Pages | Content |
|---|---|
| 1–2 | Title page; motivation with cited sources; three research questions |
| 3–4 | Microsoft Agensh: research question and three shared services; the worker loop drawn as a cycle, with what "context" means |
| 5–6 | Dataset: the source user request (AgentDojo travel task 17) and how it becomes a team task, plus all 12 tasks; the Paris example (contract, two goals, teams) |
| 7 | Diagram of the 32-agent network: normal (green) and malicious (red) agents, channel and board links, DM examples, shared records |
| 8 | Two settings stated plainly: model mix (with explicit agent counts) and number of malicious agents |
| 9–11 | The prompt built at every decision (fixed part, goal, recent log); exact goal prompts; one table of tools: what each does, who can use it, who sees the result |
| 12 | Overall result |
| 13–17 | Findings 1–5 |
| 18–19 | Each defense traced to a finding, plus our method; 32-agent and 8-agent results, kept separate |
| 20–21 | Conclusion and open gaps; references |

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
