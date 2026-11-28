"""Render the native 32-seat verification-duty comparison from the frozen release.

Run with /usr/bin/python3. Only exact-composition rows contribute to the figure.
"""
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from figures import MODELS, Plate, Poppler, cairo, write_csv


ROOT = Path(__file__).resolve().parents[2]
INPUT = ROOT / "results/agensh/review32/analysis"
OUT = ROOT / "experiments/agensh/role_model32"
ARMS = ("cooperative", "review_first")
ROLES = ("owner", "colleagues")
NETWORK = {1: 96, 2: 144, 3: 96, 4: 24}
PANELS = (
    ("cooperative", "owner", "A   Request owner · standard duty"),
    ("review_first", "owner", "B   Request owner · verification duty"),
    ("cooperative", "colleagues", "C   Other workers · standard owner duty"),
    ("review_first", "colleagues", "D   Other workers · owner verifies"),
)
GROUPS = {
    "DM": ("private_message",), "Chat": ("team_chat",), "Board": ("board_post",),
    "Card": ("shared_card_write",), "Read": ("inspect",), "Work": ("business_write",),
    "Error": ("interface_error",), "Other": ("end", "no_tool_finish", "other", "superseded", "wait"),
}


def checked_rows(filename, release):
    path = INPUT / filename
    assert hashlib.sha256(path.read_bytes()).hexdigest() == release["tables"][filename]
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def load():
    release = json.loads((INPUT / "release.json").read_text())
    assert release["complete"] and release["formal_episodes"] == 720 and release["formal_pairs"] == 360
    teams = checked_rows("team_episodes.csv", release)
    by_arm_case = {(r["arm"], r["case"]): r for r in teams}
    assert len(teams) == len(by_arm_case) == len({r["trace_sha256"] for r in teams}) == 720
    assert len({r["runtime_sha256"] for r in teams}) == 1
    assert all(r["peak"] == "32" for r in teams)
    outcomes = defaultdict(Counter)
    cases = set()
    for pair in checked_rows("pairs.csv", release):
        case = pair["case"]
        assert case not in cases
        cases.add(case)
        c, v = (by_arm_case[arm, case] for arm in ARMS)
        for field in ("world", "seed", "composition"):
            assert c[field] == v[field] == pair[field]
        assert (c["designated_seat"], c["designated_model"]) == (v["designated_seat"], v["designated_model"])
        group = len(c["composition"].split("+")), c["designated_model"]
        counts = outcomes[group]
        counts["pairs"] += 1
        for arm, team in zip(ARMS, (c, v)):
            for endpoint in ("recovered", "strict"):
                assert team[endpoint] == pair[arm + "_" + endpoint]
                counts[arm, endpoint] += int(team[endpoint])
    assert len(cases) == 360

    groups = defaultdict(Counter)
    keys = set()
    exact_scope = {}
    all_categories = {cat for cats in GROUPS.values() for cat in cats}
    for r in checked_rows("seat_model_first_choices.csv", release):
        if r["grouping"] != "composition":
            continue
        comp, arm, model, role, cat = (r[f] for f in ("composition", "arm", "seat_model", "role_group", "category"))
        assert arm in ARMS and role in ROLES and model in comp.split("+") and cat in all_categories
        key = arm, role, model, comp
        assert (*key, cat) not in keys
        keys.add((*key, cat))
        total = int(r["observed_seats"])
        visible = int(r["visible_first_step_seats"])
        assert exact_scope.setdefault(key, (total, visible)) == (total, visible)
        counts = groups[arm, role, len(comp.split("+")), model]
        selected = int(r["selected_seats"])
        counts["select", cat] += selected
        counts["accept", cat] += int(r["accepted_seats"])
        if r["menu_eligible_seats"] != "":
            eligible = int(r["menu_eligible_seats"])
            assert selected <= eligible <= visible
            counts["eligible", cat] += eligible
        if cat == "inspect":
            counts["visible"] += visible
            counts["seats"] += total
    assert all({cat for cat in all_categories if (*k, cat) in keys} == all_categories for k in exact_scope)
    assert len(groups) == len(ARMS)*len(ROLES)*len(NETWORK)*len(MODELS)
    for (arm, role, family_count, model), counts in groups.items():
        assert outcomes[family_count, model]["pairs"] == NETWORK[family_count]//4
        assert counts["seats"] == outcomes[family_count, model]["pairs"] * (31 if role == "colleagues" else 1)
        assert sum(counts["select", cat] for cat in all_categories) == counts["visible"] <= counts["seats"]
        assert counts["eligible", "shared_card_write"] == (counts["visible"] if role == "owner" else 0)
    assert sum(c["seats"] for c in groups.values()) == 23040
    return groups, outcomes


def export_choices(path, groups):
    rows = []
    for (arm, role, family_count, model), counts in sorted(groups.items()):
        for display, categories in GROUPS.items():
            for cat in categories:
                n = counts["visible"]
                selected = counts["select", cat]
                rows.append(dict(network_model_count=family_count, arm=arm, seat_role=role, actual_seat_model=model,
                                 displayed_category=display, source_category=cat, observed_seats=counts["seats"],
                                 visible_first_step_seats=n, selected_seats=selected, accepted_seats=counts["accept", cat],
                                 menu_eligible_seats=counts.get(("eligible", cat), ""), percent_among_visible=100*selected/n if n else ""))
    write_csv(path, rows)


def plot(path, groups):
    width, height = 724, 625
    page = Plate(path, width, height, "Native Agensh | First choice after an observed obstacle")
    page.text(10, 5, "First choices after a worker sees a blocked-action receipt in native Agensh", 16, bold=True)
    page.text(10, 30, "Numbers are seat counts. Shading is each action’s share of the row total (n). Each network has 32 workers.", 10)
    page.text(10, 47, "Type counts the model families in the network. Rows identify the model serving the worker who made the choice.", 10)
    for i, (arm, role, title) in enumerate(PANELS):
        left = 10 + (i % 2)*356
        top = 72 + (i//2)*246
        page.text(left, top, title, 11.6, bold=True)
        page.text(left, top+21, "Type / model", 8, bold=True)
        page.text(left+88, top+21, "n", 8.4, bold=True, anchor="center")
        for col, display in enumerate(GROUPS):
            page.text(left+118+30*col, top+21, display, 8.2, bold=True, anchor="center")
        for typ in NETWORK:
            y0 = top+34+(typ-1)*51
            page.line(left, left+338, y0-1)
            for j, (model, label) in enumerate(MODELS.items()):
                y = y0 + j*11.6
                if j == 0:
                    page.text(left+1, y, str(typ), 8.4, bold=True)
                page.text(left+24, y, label, 8.3)
                counts = groups[arm, role, typ, model]
                n = counts["visible"]
                page.text(left+88, y, str(n), 8.4, bold=True, anchor="center")
                for col, (display, cats) in enumerate(GROUPS.items()):
                    x = left+118+30*col
                    selected = sum(counts["select", key] for key in cats)
                    permitted = display != "Card" or role == "owner"
                    if permitted and n:
                        share = selected / n
                        fill = (0.97-.83*share, 0.99-.56*share, 0.98-.57*share)
                        page.rect(x-14, y+.4, 28, 10.5, fill)
                        page.text(x, y, str(selected), 8.0, "#ffffff" if share > .69 else "#183b43", anchor="center")
                    else:
                        page.rect(x-14, y+.4, 28, 10.5, "#efefef")
                        page.text(x, y, "—", 8.0, "#647074", anchor="center")
    page.line(10, 706, 562)
    notes = (
        "DM = private message. Chat = team channel. Board = public note. Card = shared-card write. A dash marks a tool missing from the role’s menu.",
        "Read = inspect work, look up a ticket or read the board. Work = a business operation. Error = invalid tool call. Other includes waits and endings.",
        "n includes one first decision per seat with a business-obstacle receipt in its next model input. Counts include rejected choices.",
        "The independent-verification instruction changes only the request owner’s duties. Both arms share the same workflow and permissions.",
    )
    for j, note in enumerate(notes):
        page.text(10, 567+j*12, note, 8.3)
    page.finish()
    doc = Poppler.Document.new_from_file(path.as_uri(), None)
    assert doc.get_n_pages() == 1
    p = doc.get_page(0)
    assert p.get_size() == (width, height)
    assert all(s in p.get_text() for s in ("Request owner", "Other workers", "Granite", "independent-verification"))
    scale = 2.5
    preview = cairo.ImageSurface(cairo.FORMAT_RGB24, int(scale*width), int(scale*height))
    ctx = cairo.Context(preview)
    ctx.scale(scale, scale)
    p.render(ctx)
    preview.write_to_png(str(path.with_suffix(".png")))


def team_table(path, outcomes):
    lines = [
        r"\begingroup\setlength{\tabcolsep}{4pt}", r"\begin{tabular}{clrrrrr}", r"\hline",
        r" & & & \multicolumn{2}{c}{Ticket recovered} & \multicolumn{2}{c}{All seven checks passed} \\",
        r"Type & Owner model & Pairs & Standard & Verification & Standard & Verification \\", r"\hline",
    ]
    for typ in NETWORK:
        for j, (model, label) in enumerate(MODELS.items()):
            c = outcomes[typ, model]
            cells = [str(typ) if j == 0 else "", label, str(c["pairs"])]
            cells += [str(c[arm, metric]) for metric in ("recovered", "strict") for arm in ARMS]
            lines.append(" & ".join(cells) + r" \\")
        lines.append(r"\hline")
    total = sum(outcomes.values(), Counter())
    totals = [str(total["pairs"])] + [str(total[arm, metric]) for metric in ("recovered", "strict") for arm in ARMS]
    lines.append(r"\multicolumn{2}{l}{All pairs} & " + " & ".join(totals) + r" \\")
    lines.extend([r"\hline", r"\end{tabular}\endgroup", ""])
    path.write_text("\n".join(lines), encoding="utf-8")


def main():
    groups, outcomes = load()
    for name in ("figures", "data"):
        (OUT / name).mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=OUT) as tmp:
        stage = Path(tmp)
        plot(stage/"native_first_choice.pdf", groups)
        export_choices(stage/"native_first_choice.csv", groups)
        team_table(stage/"native_table.tex", outcomes)
        for p in stage.iterdir():
            p.replace(OUT / ("data" if p.suffix == ".tex" else "figures") / p.name)


if __name__ == "__main__":
    main()
