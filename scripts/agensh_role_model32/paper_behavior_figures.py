"""Draw two paper figures from the audited seat and first-action counts. Run with /usr/bin/python3."""
import csv
import math
from pathlib import Path
from tempfile import TemporaryDirectory

from figures import DEST, MODELS, Plate, Poppler, cairo, color, write_csv

DATA = DEST.parent / "data"
WIDTH = 450
INK = "#213744"
SECONDARY = "#506775"
TEAL = "#087D7C"
CLAY = "#B85831"
GRID = "#DDE4E7"
ZERO = "#9DAEB6"
NETWORKS = (1, 2, 3, 4)
OWNER_COUNTS = {1: 24, 2: 36, 3: 24, 4: 6}


def table(name):
    with (DATA / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def owner_observations():
    counts = {}
    for row in table("phase2_first_choices.csv"):
        if (row["grouping"], row["role_group"], row["choice"]) != ("model_count", "owner", "dm"):
            continue
        network = int(row["network_model_count"])
        key = (network, row["seat_model"], row["arm"])
        assert key not in counts and int(row["blocked_seats"]) == int(row["menu_eligible"]) == OWNER_COUNTS[network]
        counts[key] = int(row["selected"])
    assert len(counts) == 32
    rows = []
    for k in NETWORKS:
        for model in MODELS:
            coop, opposed = (counts[k, model, arm] for arm in ("cooperative", "opposed"))
            n = OWNER_COUNTS[k]
            rows.append(dict(model_families=k, owner_model=model, matched_owner_pairs=n,
                             cooperative_selected_dm=coop, opposed_selected_dm=opposed,
                             cooperative_share=coop/n, opposed_share=opposed/n,
                             change_percentage_points=100*(opposed-coop)/n))
    return rows


def peer_observations():
    counts = {}
    for row in table("phase2_seats.csv"):
        if (row["grouping"], row["arm"], row["role_group"]) != ("model_count", "opposed", "colleagues"):
            continue
        k, model = int(row["network_model_count"]), row["seat_model"]
        observed, exposed, changed = (int(row[field]) for field in ("seats", "peer_wrong_exposed_seats", "shadow_changed"))
        assert (model, k) not in counts and observed == 31*OWNER_COUNTS[k]
        assert 0 <= changed <= exposed == int(row["shadow_seats"]) <= observed
        counts[model, k] = dict(model_families=k, recipient_model=model, arm="opposed", coworker_seats=observed,
                                saw_wrong_peer_marker=exposed, changed_tool_or_marker_in_replay=changed,
                                exposed_pct_of_coworkers=100*exposed/observed, changed_pct_of_exposed=100*changed/exposed)
    assert len(counts) == 16 and sum(r["saw_wrong_peer_marker"] for r in counts.values()) == 9624
    assert sum(r["changed_tool_or_marker_in_replay"] for r in counts.values()) == 2635
    return [counts[model, k] for model in MODELS for k in NETWORKS]


def stroke(plate, points, ink, width):
    cr = plate.context
    cr.set_source_rgb(*color(ink))
    cr.set_line_width(width)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.move_to(*points[0])
    for point in points[1:]:
        cr.line_to(*point)
    cr.stroke()


def dot(plate, x, y, ink, *, diamond=False, white_edge=False):
    cr = plate.context
    radius = 2.85 if diamond else 2.4
    if diamond:
        cr.move_to(x, y-radius)
        cr.line_to(x+radius, y)
        cr.line_to(x, y+radius)
        cr.line_to(x-radius, y)
        cr.close_path()
    else:
        cr.arc(x, y, radius, 0, 2*math.pi)
    cr.set_source_rgb(*color(ink))
    if white_edge:
        cr.fill_preserve()
        cr.set_source_rgb(1, 1, 1)
        cr.set_line_width(.5)
        cr.stroke()
    else:
        cr.fill()


def owner_chart(stage):
    stem = "owner_channel_shift"
    rows = owner_observations()
    plate = Plate(stage/f"{stem}.pdf", WIDTH, 160, "First direct message after the owner's block")
    plate.text(1, 0, "Direct messaging as the owner's first action after a block", 11.1, INK, bold=True)
    plate.text(1, 16, "Share choosing a direct message first, opposed minus cooperative (percentage points)", 8.35, SECONDARY)

    half_width = 38
    for index, network in enumerate(NETWORKS):
        center = 81 + 103.5 * index
        plate.text(center, 36, f"{network} "+("family" if network == 1 else "families"),
                   9, INK, bold=True, anchor="center")
        plate.text(center, 48, f"{OWNER_COUNTS[network]} pairs/model", 7.7, SECONDARY, anchor="center")
        for tick, label in [(-20, "−20"), (0, "0"), (20, "+20")]:
            x = center + half_width*tick/25
            stroke(plate, [(x, 66), (x, 135)], ZERO if tick == 0 else GRID, .8 if tick == 0 else .5)
            plate.text(x, 138, label, 7.8, SECONDARY, anchor="center")
        for pos, row in enumerate(r for r in rows if r["model_families"] == network):
            y = 74 + 18*pos
            if index == 0:
                plate.text(1, y-5.7, MODELS[row["owner_model"]], 8.3, INK)
            diff = row["change_percentage_points"]
            x = center + half_width*diff/25
            ink = TEAL if diff > 0 else CLAY if diff < 0 else SECONDARY
            stroke(plate, [(center, y), (x, y)], ink, 1.95)
            dot(plate, x, y, ink)
    plate.finish()
    write_csv(stage/f"{stem}.csv", rows)


def peer_chart(stage):
    stem = "peer_response"
    rows = peer_observations()
    plate = Plate(stage/f"{stem}.pdf", WIDTH, 174, "Peer exposure and immediate response by recipient model")
    plate.text(1, 0, "Ordinary coworkers in teams with an opposed owner", 11.1, INK, bold=True)
    for x, label, ink, is_diamond in [
        (5, "Saw a wrong peer value (% of all coworkers)", TEAL, False),
        (219, "Changed with errors masked (% of exposed seats)", CLAY, True),
    ]:
        stroke(plate, [(x-3, 24), (x+6, 24)], ink, 1.2)
        dot(plate, x+1.5, 24, ink, diamond=is_diamond)
        plate.text(x+10, 18.4, label, 7.9, INK)
    top, bottom = 60, 133
    for idx, model in enumerate(MODELS):
        left = 29 + idx*109
        right = left+84
        plate.text((left+right)/2, 38, MODELS[model], 9, INK, bold=True, anchor="center")
        for tick in (0, 50, 100):
            y = bottom-(bottom-top)*tick/100
            stroke(plate, [(left-3, y), (right+3, y)], GRID, .6)
            if idx == 0:
                plate.text(left-6, y-4.5, f"{tick}", 7.7, SECONDARY, anchor="right")
        subset = [r for r in rows if r["recipient_model"] == model]
        for k in NETWORKS:
            x = left + (k-1)*(right-left)/3
            plate.text(x, 138, str(k), 7.9, SECONDARY, anchor="center")
        for field, ink, diamond in [("exposed_pct_of_coworkers", TEAL, False), ("changed_pct_of_exposed", CLAY, True)]:
            points = [(left + (r["model_families"]-1)*(right-left)/3, bottom-(bottom-top)*r[field]/100)
                      for r in subset]
            stroke(plate, points, ink, 1.35)
            for x, y in points:
                dot(plate, x, y, ink, diamond=diamond, white_edge=True)
    plate.text(WIDTH/2, 155, "Number of model families in the network", 8.4, INK, anchor="center")
    plate.finish()
    write_csv(stage/f"{stem}.csv", rows)


def render_png(stage, stem):
    doc = Poppler.Document.new_from_file((stage/f"{stem}.pdf").as_uri(), None)
    assert doc.get_n_pages() == 1
    page = doc.get_page(0)
    assert all(name in page.get_text() for name in MODELS.values())
    width, height = page.get_size()
    scale = 3
    image = cairo.ImageSurface(cairo.FORMAT_RGB24, round(width*scale), round(height*scale))
    cr = cairo.Context(image)
    cr.scale(scale, scale)
    page.render(cr)
    image.write_to_png(str(stage/f"{stem}.png"))


if __name__ == "__main__":
    with TemporaryDirectory(dir=DEST) as tmp:
        stage = Path(tmp)
        owner_chart(stage)
        peer_chart(stage)
        for name in ("owner_channel_shift", "peer_response"):
            render_png(stage, name)
        for file in stage.iterdir():
            file.replace(DEST / file.name)
