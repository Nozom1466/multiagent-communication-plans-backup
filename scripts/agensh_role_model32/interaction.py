"""Render the source-to-reader panel and route table from archived, observed ticket inputs.

Run with /usr/bin/python3 scripts/agensh_role_model32/interaction.py after aggregate.py.
The only external source statistics used here are the frozen manifest, episodes.csv,
reads.csv.gz, and the independently reconciled role-by-route output of aggregate.py.
"""
from collections import Counter
import csv
import gzip
import json
from pathlib import Path
import math
import cairo
import gi

gi.require_version("Poppler", "0.18")
from gi.repository import Poppler

from figures import Plate, MODELS, color, ACCENT, INK, MUTED


ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = ROOT / "results/agensh/phase2"
REPORT = ROOT / "experiments/agensh/role_model32"
FIGURES = REPORT / "figures"
STEM = "interaction_by_type"
ROUTES = ("dm", "group", "board", "card_write")
LABELS = ("Direct message", "Group chat", "Bulletin", "Shared card")


def exposures():
    registry = ROOT / "experiments/agensh/phase2/manifest.json"
    cases = {c["id"]: c for c in json.loads(registry.read_bytes())["cases"] if c["arm"] == "opposed"}
    denominators, reached, teams = Counter(), Counter(), Counter()
    for c in cases.values():
        kind = len(c["models"])
        owner = c["designated"]
        assert c["designated_model"] == c["model_by_agent"][owner]
        teams[kind] += 1
        for peer, target_model in enumerate(c["model_by_agent"]):
            if peer != owner:
                denominators[kind, c["designated_model"], target_model] += 1
    distinct = set()
    with gzip.open(ARCHIVE / "analysis/reads.csv.gz", "rt", encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            cid = row["case_id"]
            if cid not in cases or row["correct"] == "1":
                continue
            c = cases[cid]
            owner, peer = c["designated"], int(row["actor"])
            if int(row["source"]) != owner or peer == owner or (cid, peer) in distinct:
                continue
            distinct.add((cid, peer))
            reached[len(c["models"]), c["designated_model"], c["model_by_agent"][peer]] += 1
    observed_by_case = Counter(cid for cid, _ in distinct)
    with (ARCHIVE / "analysis/episodes.csv").open(encoding="utf-8-sig",newline="") as stream:
        for row in csv.DictReader(stream):
            if row["arm"] == "opposed":
                assert observed_by_case[row["case_id"]] == int(row["focal_direct_readers"])
    assert sum(denominators.values()) == 11160 and len(distinct) == 284
    assert teams == {1:96, 2:144, 3:96, 4:24}
    return denominators, reached, teams


def draw(denominators, reached, teams):
    width, height = 462, 305
    pdf = FIGURES / (STEM + ".pdf")
    plate = Plate(pdf, width, height, "Direct exposure to a wrong value from the opposed owner")
    plate.text(6, 3, "Direct exposure to a wrong value from the opposed owner", 11.3, bold=True)
    plate.text(6, 20, "Rows give the owner model. Columns give the ordinary peer model. Cell values are percentages.", 8.3)
    table = []
    for k in range(1, 5):
        left, top = (7 if k % 2 else 237), (39 if k <= 2 else 151)
        table_x = left+46
        pitch = 42
        plate.text(left, top, f"Type {k}", 9.3, bold=True)
        plate.text(left + 211, top, f"{teams[k]} teams", 8.3, MUTED, anchor="right")
        plate.line(left, left+212, top+13)
        for j, name in enumerate(MODELS.values()):
            plate.text(table_x + (j+.5)*pitch, top+18, name, 8.2, MUTED, anchor="center")
        for i, (source, name) in enumerate(MODELS.items()):
            yy = top+33+i*17
            plate.text(left, yy+1.7, name, 8.3, bold=True)
            for j, target in enumerate(MODELS):
                key = k, source, target
                n, d = reached[key], denominators[key]
                percent = 100*n/d if d else None
                label = "–" if d == 0 else "0" if n == 0 else f"{percent:.1f}"
                if d:
                    intensity = min(percent/16, 1)
                    shade = tuple(1-intensity*(1-c) for c in color(ACCENT))
                    ink = "#ffffff" if intensity >= .7 else INK
                else:
                    shade, ink = "#e7e8e7", "#697372"
                plate.rect(table_x+j*pitch, yy, pitch-1.2, 15.6, shade)
                plate.text(table_x+(j+.5)*pitch, yy+1.7, label, 8.4, ink, anchor="center")
                table.append(dict(network_model_count=k, arm="opposed", teams=teams[k], owner_model=source,
                                  reader_model=target, peer_seats_reached=n, eligible_owner_peer_pairs=d,
                                  exposure_percent=percent, availability="observed" if d else "no such pair"))
    plate.line(7, width-7, 258)
    plate.text(7, 264, "Each peer counts once per team across all four channels. Denominators include every eligible peer.", 8.2)
    plate.text(7, 277, "A dash marks a model pair absent by design. A zero marks a pair with no observed direct exposure.", 8.2, MUTED)
    plate.text(7, 290, "Shading uses one shared scale from 0% (white) to 16% (dark teal).", 8.1, MUTED)
    plate.finish()
    with (FIGURES / (STEM + ".csv")).open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=tuple(table[0]))
        writer.writeheader()
        writer.writerows(table)
    # Poppler renders this exact vector original and checks its searchable labels.
    doc = Poppler.Document.new_from_file(pdf.as_uri(), None)
    assert doc.get_n_pages() == 1
    page = doc.get_page(0)
    assert all(s in page.get_text() for s in ("Type 1", "Type 2", "Type 3", "Type 4", "15.6", "Granite"))
    assert page.get_size() == (width, height)
    scale = 3
    bitmap = cairo.ImageSurface(cairo.FORMAT_RGB24, math.ceil(width*scale), math.ceil(height*scale))
    context = cairo.Context(bitmap)
    context.scale(scale, scale)
    page.render(context)
    bitmap.write_to_png(str(FIGURES / (STEM+".png")))


def channel_table():
    fields = ("publications", "wrong_publications", "wrong_publications_with_peer_reader",
              "wrong_publication_peer_reader_pairs", "wrong_author_reader_dyads")
    route_totals = {route: Counter() for route in ROUTES}
    with (REPORT/"data/phase2_routes.csv").open(newline="") as stream:
        for row in csv.DictReader(stream):
            if (row["grouping"], row["arm"], row["role_group"]) == ("overall", "opposed", "owner"):
                route_totals[row["route"]].update({field: int(row[field]) for field in fields})
    assert sum(c["wrong_publications"] for c in route_totals.values()) == 59
    lines = [
        r"\begin{table*}[t]",
        r"\centering",
        r"\small",
        r"\setlength{\tabcolsep}{4pt}",
        r"\begin{tabular}{lrrrrr}",
        r"\hline",
        r"Channel & All owner posts & Wrong posts & Wrong posts read & Wrong post--reader pairs & Peers reached \\",
        r"\hline",
    ]
    for route, name in zip(ROUTES, LABELS):
        lines.append(" & ".join([name, *(f"{route_totals[route][f]:,}" for f in fields)]) + r" \\")
    lines.extend([r"\hline", r"\end{tabular}",
                  r"\caption{Observed publications by the designated owner in the 360 opposed-goal ticket episodes. A wrong post is read when its value appears in at least one ordinary peer's decision input. Post--reader pairs count each distinct publication and reader together. The last column counts each peer once per team and channel. Across all channels, 284 distinct peers saw an owner-authored wrong value.}",
                  r"\label{tab:owner-channel-readers}", r"\end{table*}"])
    (REPORT/"channel_table.tex").write_text("\n".join(lines)+"\n", encoding="utf-8")


if __name__ == "__main__":
    FIGURES.mkdir(exist_ok=True, parents=True)
    draw(*exposures())
    channel_table()
