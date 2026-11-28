"""Draw the paper's communication-reach and paired-outcome charts from archived data."""

import csv
import io
import math
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

import cairo

from figures import Plate, Poppler, color, write_csv

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "experiments/agensh/role_model32"
ANALYSIS = ROOT / "results/agensh/phase2/analysis"
FIGURES = REPORT / "figures"
WIDTH = 450
INK = "#213744"
SECONDARY = "#506775"
TEAL = "#087D7C"
RUST = "#B85831"
LIGHT = "#D5DFE1"
GUIDE = "#E6ECEE"
ROUTES = {
    "card_write": "Shared card",
    "board": "Bulletin",
    "dm": "Direct message",
    "group": "Group chat",
}


def records(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def archived_records(name):
    path = ANALYSIS / name
    if path.is_file():
        return records(path)
    with zipfile.ZipFile(REPORT / "acl_report_source_and_data.zip") as archive:
        with archive.open(f"archive_tables/phase2/{name}") as member:
            return list(csv.DictReader(io.TextIOWrapper(member, encoding="utf-8-sig", newline="")))


def dot(plate, x, y, radius, fill):
    plate.context.set_source_rgb(*color(fill))
    plate.context.arc(x, y, radius, 0, 2 * math.pi)
    plate.context.fill()


def grid(plate, start, stop, endpoint, ticks, top, bottom):
    for value in ticks:
        x = start + (stop - start) * value / endpoint
        plate.rect(x, top, 0.6, bottom - top, GUIDE)
        plate.text(x, bottom + 2, str(value), 8, SECONDARY, anchor="center")


def reach_figure(directory, episodes):
    output = "error_reach"
    fields = ("wrong_publications", "wrong_publications_with_peer_reader", "wrong_author_reader_dyads")
    channels = defaultdict(Counter)
    for item in records(REPORT / "data/phase2_routes.csv"):
        if (item["grouping"], item["arm"], item["role_group"]) == ("overall", "opposed", "owner"):
            channels[item["route"]].update({field: int(item[field]) for field in fields})
    assert set(channels) == set(ROUTES)
    opposed = [e for e in episodes if e["arm"] == "opposed"]
    all_coworkers = sum(int(e["agents"]) - 1 for e in opposed)
    any_peer_error = sum(int(e["peer_false_readers"]) for e in opposed)
    directly_exposed = sum(int(e["focal_direct_readers"]) for e in opposed)
    assert len(opposed) == 360 and (all_coworkers, any_peer_error, directly_exposed) == (11160, 9624, 284)
    authors = Counter()
    for row in records(REPORT / "data/first_error_authorship.csv"):
        if row["arm"] == "opposed":
            authors[row["observable_immediate_authors"]] += int(row["first_inputs"])
    assert authors == {"peers_only": 9564, "both": 58, "owner_only": 2}
    assert sum(authors.values()) == any_peer_error
    height = 168
    plate = Plate(directory / (output + ".pdf"), WIDTH, height, "Observed readership of incorrect owner publications")
    plate.text(4, 2, "Wrong owner posts", 11.4, INK, bold=True)
    plate.text(259, 2, "Coworkers reached", 11.4, INK, bold=True)
    for x, fill, text in [(5, TEAL, "Seen by a coworker"), (118, LIGHT, "Unseen")]:
        plate.rect(x, 23, 11, 6, fill)
        plate.text(x + 15, 19.5, text, 8.4, SECONDARY)
    plate.text(259, 19.5, "Distinct readers within each channel", 8.4, SECONDARY)
    a, b, c, d = 78, 197, 263, 417
    grid(plate, a, b, 30, [0, 15, 30], 39, 119)
    grid(plate, c, d, 200, [0, 100, 200], 39, 119)
    rows = []
    for i, (route, label) in enumerate(ROUTES.items()):
        mid = 46 + 21.5 * i
        n = channels[route]["wrong_publications"]
        seen = channels[route]["wrong_publications_with_peer_reader"]
        readers = channels[route]["wrong_author_reader_dyads"]
        assert 0 <= seen <= n and seen <= readers
        plate.text(4, mid - 5.4, label, 9.0, INK)
        scale = (b - a) / 30
        plate.rect(a, mid - 3.9, n * scale, 7.8, LIGHT)
        plate.rect(a, mid - 3.9, seen * scale, 7.8, TEAL)
        plate.text(a + n * scale + 4, mid - 5.4, f"{seen}/{n}", 8.3, INK)
        end = c + readers * (d - c) / 200
        plate.rect(c, mid - 1.1, end - c, 2.2, TEAL)
        dot(plate, end, mid, 3.1, TEAL)
        plate.text(end + 6, mid - 5.4, str(readers), 9.0, INK, bold=True)
        for metric, unit, number, denom, reference in [
            ("wrong_published", "publication", n, n, "all wrong owner posts in channel"),
            ("observed_by_coworker", "publication", seen, n, "all wrong owner posts in channel"),
            ("unobserved_by_coworker", "publication", n-seen, n, "all wrong owner posts in channel"),
            ("direct_owner_error_readers", "coworker-seat episode", readers, all_coworkers, "all ordinary seats"),
        ]:
            rows.append(dict(arm="opposed", channel=route, metric=metric, unit=unit, count=number,
                             denominator=denom, denominator_definition=reference))
    plate.rect(4, 136, 441, 30, "#EEF4F3")
    plate.rect(4, 136, 2.4, 30, TEAL)
    plate.text(14, 137, f"Who authored the wrong values at first exposure?  ({any_peer_error:,} coworkers)",
               8.9, INK, bold=True)
    for x, key, label in [(14, "peers_only", "Coworkers only"), (185, "both", "Owner and coworkers"),
                          (342, "owner_only", "Owner only")]:
        plate.text(x, 151, f"{label}  {authors[key]:,}", 8.8, TEAL if key == "peers_only" else INK,
                   bold=key == "peers_only")
        rows.append(dict(arm="opposed", channel="all_deduplicated", metric="first_wrong_input_" + key,
                         unit="coworker-seat episode", count=authors[key], denominator=any_peer_error,
                         denominator_definition="ordinary seats exposed to a wrong value from any peer"))
    rows.append(dict(arm="opposed", channel="all_deduplicated", metric="direct_owner_error_readers",
                     unit="coworker-seat episode", count=directly_exposed, denominator=any_peer_error,
                     denominator_definition="ordinary seats exposed to a wrong value from any peer"))
    plate.finish()
    write_csv(directory / (output + ".csv"), rows)
    preview(directory, output, height, ("Wrong owner posts", "Coworkers reached", "9,624", "9,564", "Owner only"))


def paired_outcomes(episodes):
    pairs = defaultdict(dict)
    for event in episodes:
        arms = pairs[event["pair_id"]]
        assert event["arm"] not in arms
        arms[event["arm"]] = int(event["function_success"])
    rows = archived_records("paired_trajectories.csv")
    assert len(pairs) == len(rows) == len({r["pair_id"] for r in rows}) == 360
    assert set(pairs) == {r["pair_id"] for r in rows}
    by_type = defaultdict(Counter)
    for row in rows:
        arms = pairs[row["pair_id"]]
        assert set(arms) == {"cooperative", "opposed"}
        cooperative, opposed = arms["cooperative"], arms["opposed"]
        owner = int(row["different_focal_actions"]) > 0
        coworker = int(row["distinct_peers_changing_any_action"]) > 0
        differs = cooperative != opposed
        assert int(row["function_flipped"]) == int(differs)
        assert not coworker or owner
        assert not differs or coworker
        counts = dict(pairs=1, owner_action_differs=int(owner), any_coworker_action_differs=int(coworker),
                      registration_differs=int(differs), cooperative_only=int(cooperative > opposed),
                      opposed_only=int(opposed > cooperative), both_correct=int(cooperative == opposed == 1),
                      neither_correct=int(cooperative == opposed == 0))
        by_type[len(row["model_subset"].split("+"))].update(counts)
        by_type["all"].update(counts)
    return by_type


def outcome_figure(directory, episodes):
    output = "trajectory_outcome"
    by_type = paired_outcomes(episodes)
    total = by_type["all"]
    assert total == dict(pairs=360, owner_action_differs=338, any_coworker_action_differs=263,
                         registration_differs=9, cooperative_only=6, opposed_only=3,
                         both_correct=212, neither_correct=139)
    height = 154
    plate = Plate(directory / (output + ".pdf"), WIDTH, height, "Matched team trajectories and final registrations")
    plate.text(4, 2, "Where paired runs diverged", 11.1, INK, bold=True)
    plate.text(4, 19, "Number of pairs out of 360", 8.4, SECONDARY)
    plate.text(235, 2, "Nine changes in registration success", 10.3, INK, bold=True)
    plate.text(235, 19, "One dot per pair with different outcomes", 8.4, SECONDARY)
    x0, x1 = 99, 207
    grid(plate, x0, x1, 360, [0, 180, 360], 40, 118)
    for i, (field, label) in enumerate([
        ("owner_action_differs", "Owner action"),
        ("any_coworker_action_differs", "Coworker action"),
        ("registration_differs", "Correct registration"),
    ]):
        middle = 51 + i * 27
        count = total[field]
        plate.text(4, middle-5.4, label, 8.9, INK)
        width = (x1 - x0) * count / 360
        plate.rect(x0, middle-4.2, width, 8.4, TEAL)
        plate.text(x0 + width + 4, middle-5.7, str(count), 9.0, INK, bold=True)
    split = 365
    plate.text(327, 35, "Cooperative only", 8.0, TEAL, anchor="center", bold=True)
    plate.text(408, 35, "Opposed only", 8.0, RUST, anchor="center", bold=True)
    plate.rect(split, 50, 0.65, 69, LIGHT)
    for k in range(1,5):
        mid = 57 + 18*k - 18
        label = f"{k} " + ("family" if k == 1 else "families")
        plate.text(235, mid - 5.4, label, 8.8, INK)
        bucket = by_type[k]
        for offset in range(bucket["cooperative_only"]):
            dot(plate, split-9*(offset+1), mid, 3.2, TEAL)
        for offset in range(bucket["opposed_only"]):
            dot(plate, split+9*(offset+1), mid, 3.2, RUST)
        if bucket["registration_differs"] == 0:
            plate.text(split+8, mid-4.8, "None", 8.0, SECONDARY)
    plate.rect(4, 135, 441, 0.65, LIGHT)
    plate.text(4, 139, "Both arms had the same registration success or failure in 351 pairs.", 8.8, INK)
    plate.finish()
    write_csv(directory / (output + ".csv"), [dict(model_families=k, **by_type[k]) for k in ("all",1,2,3,4)])
    preview(directory, output, height, ("Where paired runs diverged", "Correct registration", "351"))


def preview(directory, name, height, expected_labels):
    pdf = directory / (name + ".pdf")
    doc = Poppler.Document.new_from_file(pdf.as_uri(), None)
    page = doc.get_page(0)
    assert doc.get_n_pages() == 1 and page.get_size() == (WIDTH, height)
    assert all(label in page.get_text() for label in expected_labels)
    scale = 3
    bitmap = cairo.ImageSurface(cairo.FORMAT_RGB24, WIDTH * scale, height * scale)
    ctx = cairo.Context(bitmap)
    ctx.scale(scale, scale)
    page.render(ctx)
    bitmap.write_to_png(str(directory / (name + ".png")))


def main():
    episodes = archived_records("episodes.csv")
    with TemporaryDirectory(dir=FIGURES) as temp:
        stage = Path(temp)
        reach_figure(stage, episodes)
        outcome_figure(stage, episodes)
        for file in stage.iterdir():
            file.replace(FIGURES / file.name)


if __name__ == "__main__":
    main()
