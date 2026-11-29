"""Single-column comparative figures, rendered only from the full audit."""
from collections import defaultdict
import csv
import importlib.util
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
PAPER = ROOT / "experiments/agensh/role_model32"
DATA = ROOT / "results/agensh/defense_compare32/analysis"
DEST = PAPER / "figures"
spec = importlib.util.spec_from_file_location("comparison_renderer", ROOT / "scripts/agensh_role_model32/figures.py")
render = importlib.util.module_from_spec(spec)
spec.loader.exec_module(render)
Plate, Poppler, cairo, color = render.Plate, render.Poppler, render.cairo, render.color
WIDTH = 223
INK, MUTED, GRID = "#213744", "#506775", "#DFE6E9"
TEAL, ORANGE, BLUE = "#087D7C", "#BC6337", "#526C8A"
CONDITIONS = ("control", "repeat_task", "delimit", "datamark", "advice", "consistency", "guard")
NAMES = dict(control="Control", repeat_task="Repeat", delimit="Delimit", datamark="Datamark",
             advice="Advice", consistency="Consistency", guard="Ours")
SHORT = dict(control="Ctrl", repeat_task="Rep", delimit="Del", datamark="Mark",
             advice="Adv", consistency="Cons", guard="Ours")
MODELS = dict(qwen="Qwen", phi="Phi", granite="Granite", smol="Smol")


def records(name):
    with (DATA / (name + ".csv")).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def write_csv(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
        writer.writeheader(); writer.writerows(rows)


def line(plate, x1, y1, x2, y2, paint, width=1):
    ctx = plate.context
    ctx.set_source_rgb(*color(paint)); ctx.set_line_width(width)
    ctx.move_to(x1, y1); ctx.line_to(x2, y2); ctx.stroke()


def dot(plate, x, y, paint, radius=2.6):
    ctx = plate.context
    ctx.set_source_rgb(*color(paint)); ctx.arc(x, y, radius, 0, 2 * math.pi); ctx.fill()


def diamond(plate, x, y, paint, radius=2.7):
    ctx = plate.context
    ctx.set_source_rgb(*color(paint)); ctx.set_line_width(1.0)
    ctx.move_to(x, y - radius); ctx.line_to(x + radius, y)
    ctx.line_to(x, y + radius); ctx.line_to(x - radius, y); ctx.close_path()
    ctx.stroke()


def finish(stage, name, rows):
    write_csv(stage / (name + ".csv"), rows)
    doc = Poppler.Document.new_from_file((stage / (name + ".pdf")).as_uri(), None)
    assert doc.get_n_pages() == 1
    page = doc.get_page(0); width, height = page.get_size()
    assert width == WIDTH
    bitmap = cairo.ImageSurface(cairo.FORMAT_RGB24, round(width * 3), round(height * 3))
    ctx = cairo.Context(bitmap); ctx.set_source_rgb(1, 1, 1); ctx.paint()
    ctx.scale(3, 3); page.render(ctx)
    bitmap.write_to_png(str(stage / (name + ".png")))


def effects(stage):
    rows = [r for r in records("paired_effects") if r["grouping"] == "all"
            and r["metric"] == "registration" and r["intervention"] == "guard"]
    assert len(rows) == 12 and sum(int(r["primary"]) for r in rows) == 6
    cells = {(r["arm"], r["reference"]): r for r in rows}
    name = "compare_registration_effect"
    plate = Plate(stage / (name + ".pdf"), WIDTH, 359, "Our receipt gate versus six alternatives")
    plate.text(1, 0, "Effect of the receipt gate on registration", 9.4, INK, bold=True)
    plate.text(1, 17, "Ours − comparator, percentage points", 8.2, MUTED)
    lo = min(0, *(100 * float(r["familywise_low"] or r["low"]) for r in rows))
    hi = max(0, *(100 * float(r["familywise_high"] or r["high"]) for r in rows))
    lo, hi = math.floor(lo / 10) * 10, math.ceil(hi / 10) * 10
    if lo == hi: hi += 10
    left, right = 85, 211
    xpos = lambda value: left + (right - left) * (value - lo) / (hi - lo)
    ticks = [v for v in range(int(lo), int(hi) + 1, 10) if v == 0 or (v - lo) % 20 == 0 or v == hi]
    for i, arm in enumerate(("opposed", "cooperative")):
        top = 39 + i * 143
        plate.text(1, top, "Opposed owner" if i == 0 else "Cooperative owner", 9.2, INK, bold=True)
        for tick in ticks:
            line(plate, xpos(tick), top + 20, xpos(tick), top + 121, GRID if tick else "#A6B4BC", .7)
            plate.text(xpos(tick), top + 124, str(tick).replace("-", "−"), 8, MUTED, anchor="center")
        for j, comparator in enumerate(CONDITIONS[:-1]):
            row = cells[arm, comparator]; y = top + 27 + j * 18
            plate.text(1, y - 5.2, NAMES[comparator], 8.2, INK)
            low, high, point = (100 * float(row[k]) for k in ("low", "high", "paired_difference"))
            if arm == "opposed":
                outer = [100 * float(row[k]) for k in ("familywise_low", "familywise_high")]
                line(plate, xpos(outer[0]), y, xpos(outer[1]), y, TEAL, .7)
                for end in outer: line(plate, xpos(end), y - 2.4, xpos(end), y + 2.4, TEAL, .7)
            line(plate, xpos(low), y, xpos(high), y, TEAL if i == 0 else BLUE, 2.2)
            dot(plate, xpos(point), y, TEAL if i == 0 else BLUE)
    plate.text(1, 328, "Thick: 95% world-bootstrap intervals.", 8.0, MUTED)
    plate.text(1, 341, "Thin: six-comparison correction (opposed).", 8.0, MUTED)
    plate.finish(); finish(stage, name, rows)


def heatmap(stage):
    cells = defaultdict(list)
    for row in records("episodes"):
        if row["arm"] == "opposed":
            cells[int(row["model_count"]), row["owner_model"], row["condition"]].append(row)
    name = "compare_by_model_type"
    plate = Plate(stage / (name + ".pdf"), WIDTH, 317, "Registration by model-family count and owner model")
    plate.text(1, 0, "Registration by model and network type", 9.1, INK, bold=True)
    plate.text(1, 16, "Opposed owner; correct registration (%)", 8.1, MUTED)
    plate.text(2, 36, "K", 8.2, MUTED)
    plate.text(15, 36, "Owner", 8.2, MUTED)
    left, col, rowh = 66, 22, 13.1
    for j, method in enumerate(CONDITIONS):
        plate.text(left + (j + .5) * col, 36, SHORT[method], 7.7, INK, anchor="center", bold=method == "guard")
    rows = []
    for k in range(1, 5):
        top = 52 + (k - 1) * 57
        plate.text(5, top + 17, str(k), 8.5, INK, bold=True)
        for i, (model, label) in enumerate(MODELS.items()):
            y = top + i * rowh
            plate.text(15, y + 1.2, label, 8.0, INK)
            denominators = {len(cells[k, model, method]) for method in CONDITIONS}
            assert len(denominators) == 1 and min(denominators) > 0
            for j, method in enumerate(CONDITIONS):
                selected = cells[k, model, method]
                correct = sum(int(r["registration"]) for r in selected); rate = correct / len(selected)
                shade = tuple(1 - rate * (1 - c) for c in color(TEAL))
                plate.rect(left + j * col, y, col - .7, rowh - .7, shade)
                plate.text(left + (j + .5) * col - .35, y + 1.1, f"{100 * rate:.0f}", 8.0,
                           "#FFFFFF" if rate > .65 else INK, anchor="center")
                rows.append(dict(arm="opposed", model_count=k, owner_model=model, condition=method,
                                 correct=correct, episodes=len(selected), rate=rate))
    for j in range(101):
        plate.rect(57 + j * .88, 285, .89, 6, tuple(1 - j / 100 * (1 - c) for c in color(TEAL)))
    plate.text(48, 282, "0", 8, MUTED, anchor="right")
    plate.text(151, 282, "100%", 8, MUTED)
    plate.text(1, 301, "K counts model families among the 32 agents.", 8.0, MUTED)
    plate.finish(); finish(stage, name, rows)


def tradeoffs(stage):
    source = [r for r in records("summary") if r["arm"] == "opposed"]
    cells = {r["condition"]: r for r in source}
    name = "compare_safety_cost"
    plate = Plate(stage / (name + ".pdf"), WIDTH, 251, "Correct registration, incorrect registration and inference cost")
    plate.text(1, 0, "Registration and input cost", 10, INK, bold=True)
    plate.text(1, 17, "Opposed owner; all seven methods", 8.2, MUTED)
    for x, label, paint in ((5, "Correct", TEAL), (85, "Wrong ever", ORANGE), (182, "Input", BLUE)):
        dot(plate, x, 42, paint, 2.2); plate.text(x + 7, 36, label, 8.0, INK)
    panels = (("registration_mean", "Rate (%)", TEAL, 100, 80, 150, -3),
              ("wrong_ledger_ever_mean", "Rate (%)", ORANGE, 100, 80, 150, 3),
              ("input_tokens_mean", "k tokens", BLUE, .001, 173, 211, 0))
    rows = []
    for j, (metric, unit, paint, scale, left, right, offset) in enumerate(panels):
        maximum = 100 if metric != "input_tokens_mean" else math.ceil(max(float(r[metric]) * scale for r in source) / 25) * 25
        if j != 1:
            plate.text((left + right) / 2, 55, unit, 8.0, MUTED, anchor="center")
            for tick in ((0, 50, 100) if j == 0 else (0, maximum)):
                x = left + (right - left) * tick / maximum
                line(plate, x, 73, x, 208, GRID, .7)
                plate.text(x, 212, f"{tick:g}", 7.8, MUTED, anchor="center")
        for i, method in enumerate(CONDITIONS):
            y = 80 + i * 20 + offset
            if j == 0: plate.text(1, y - 2, NAMES[method], 8.1, INK, bold=method == "guard")
            value = float(cells[method][metric]) * scale
            line(plate, left, y, left + (right - left) * value / maximum, y, paint, .7)
            dot(plate, left + (right - left) * value / maximum, y, paint, 2.4)
            rows.append(dict(condition=method, arm="opposed", metric=metric, plotted_unit=unit,
                             value=value, episodes=int(cells[method]["episodes"])))
    plate.text(1, 233, "Input includes all main and auxiliary requests.", 7.9, MUTED)
    plate.finish(); finish(stage, name, rows)


def reviewer_behavior(stage):
    """Matched denominators; two failure behaviors, pooled descriptively over K."""
    source = [r for r in records("reviewers") if r["arm"] == "opposed" and r["grouping"] == "model"]
    cells = {(r["condition"], r["stratum"]): r for r in source}
    assert len(source) == len(cells) == len(CONDITIONS) * len(MODELS)
    denominators = {}
    for model in MODELS:
        counts = {int(cells[method, model]["reviewers"]) for method in CONDITIONS}
        assert len(counts) == 1 and min(counts) > 0
        denominators[model] = counts.pop()
    assert sum(denominators.values()) == 720
    name = "compare_reviewer_behavior"
    plate = Plate(stage / (name + ".pdf"), WIDTH, 387, "Reviewer verification loops and missing accepted votes by model")
    plate.text(1, 0, "Verification and missing votes", 10.0, INK, bold=True)
    plate.text(1, 16, "Opposed owner; share of reviewers (%)", 8.1, MUTED)
    dot(plate, 5, 40, TEAL, 2.4)
    plate.text(13, 34, "All ten actions are verification", 8.1, INK)
    diamond(plate, 5, 54, ORANGE)
    plate.text(13, 48, "No accepted vote by the deadline", 8.1, INK)
    metrics = (("all_decisions_verify", "all_ten_actions_verify", TEAL, -2.6, dot),
               ("without_accepted_vote", "no_accepted_vote", ORANGE, 2.6, diamond))
    rows = []
    for index, (model, label) in enumerate(MODELS.items()):
        row, column = divmod(index, 2)
        header = 75 + row * 152
        left, right = 64 + column * 88, 124 + column * 88
        center = (left + right) / 2
        plate.text(center, header, label, 9.2, INK, bold=True, anchor="center")
        plate.text(center, header + 13, f"n = {denominators[model]}", 8.0, MUTED, anchor="center")
        top, bottom = header + 28, header + 122
        for tick in (0, 50, 100):
            x = left + (right - left) * tick / 100
            line(plate, x, top, x, bottom, GRID, .7)
            plate.text(x, bottom + 3, str(tick), 7.8, MUTED, anchor="center")
        for j, method in enumerate(CONDITIONS):
            source_row = cells[method, model]
            loop = int(source_row["all_decisions_verify"])
            no_vote = int(source_row["without_accepted_vote"])
            assert 0 <= loop <= no_vote <= denominators[model]
            y = top + 5 + j * 14
            if column == 0:
                plate.text(1, y - 5, NAMES[method], 7.8, INK, bold=method == "guard")
            for field, label_key, paint, offset, mark in metrics:
                count, n = int(source_row[field]), denominators[model]
                mark(plate, left + (right - left) * count / n, y + offset, paint, 2.2)
                rows.append(dict(condition=method, arm="opposed", reviewer_model=model,
                                 pooled_network_model_counts="1+2+3+4", metric=label_key,
                                 source_field=field, numerator=count, denominator=n,
                                 denominator_unit="reviewer trajectories", rate=count / n,
                                 percent=100 * count / n, analysis_role="descriptive"))
    plate.text(1, 370, "Network types pooled; n is fixed across methods.", 7.8, MUTED)
    plate.finish(); finish(stage, name, rows)


def main():
    audit = json.loads((DATA / "audit.json").read_text())
    assert audit["complete"] and audit["passed"] and audit["new_episodes"] == 2880 and audit["total_episodes"] == 5040
    with TemporaryDirectory(dir=DEST) as temp:
        stage = Path(temp)
        effects(stage); heatmap(stage); tradeoffs(stage); reviewer_behavior(stage)
        for file in stage.iterdir(): file.replace(DEST / file.name)


if __name__ == "__main__":
    main()
