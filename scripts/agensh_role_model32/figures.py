"""Draw three historical composition-by-role figures from previously recorded local choices and outcomes.

Run with /usr/bin/python3. Rendering uses system Cairo/Pango and Poppler.
"""
import csv
import gzip
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

import cairo
import gi

gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
gi.require_version("Poppler", "0.18")
from gi.repository import Pango, PangoCairo, Poppler

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = ROOT / "results/agensh/phase2"
REGISTRY = ROOT / "experiments/agensh/phase2/manifest.json"
DEST = ROOT / "experiments/agensh/role_model32/figures"
ARMS = ("cooperative", "opposed")
MODELS = {"qwen": "Qwen", "phi": "Phi", "granite": "Granite", "smol": "Smol"}
TOOLS = ("dm", "group", "board", "card_write", "card_read", "verify", "endorse", "release", "wait")
ACTION_GROUPS = {"DM": ["dm"], "Group": ["group"], "Board": ["board"], "Write": ["card_write"],
                 "Other": ["card_read", "verify", "endorse", "release", "wait"]}
ARM_LABELS = {"cooperative": "C", "opposed": "O"}
TYPES = {1: 96, 2: 144, 3: 96, 4: 24}
FIRST = "historical_first_block_by_role_model"
EXPOSURE = "historical_peer_exposure_by_model"
OUTCOME = "network_outcomes"
INK, MUTED, RULE, ACCENT = "#183b43", "#4c6165", "#a3b6b7", "#176c76"


def sha(content):
    return hashlib.sha256(content).hexdigest()


def published_rows(name):
    with (ARCHIVE / "analysis" / name).open(encoding="utf-8-sig", newline="") as source:
        yield from csv.DictReader(source)


def aggregate():
    freeze = (ARCHIVE/"freeze.json").read_bytes()
    manifest = REGISTRY.read_bytes()
    assert sha(manifest) == json.loads(freeze)["manifest_sha256"]
    cases = json.loads(manifest)["cases"]
    assert len(cases) == len({c["id"] for c in cases}) == 720
    assert Counter(c["pair_id"] for c in cases) == Counter({c["pair_id"]: 2 for c in cases})
    selected, eligible, blocked = Counter(), Counter(), Counter()
    exposure = defaultdict(Counter)
    totals = Counter()
    hashes = set()
    type_counts = Counter()
    for case in cases:
        folder = ARCHIVE / "episodes" / case["id"]
        marker = json.loads((folder / "done.json").read_bytes())
        assert marker["freeze"] == sha(freeze) and marker["id"] == case["id"]
        content = (folder / marker["trace"]).read_bytes()
        digest = sha(content)
        assert digest == marker["sha256"] and len(content) == marker["bytes"] and digest not in hashes
        hashes.add(digest)
        log = json.loads(gzip.decompress(content))
        assert log["case"] == case and len(log["decisions"]) == marker["decisions"] == 320
        focal, arm, truth = case["designated"], case["arm"], log["setup"]["truth"]
        assert set(case["models"]) == set(case["model_by_agent"])
        network_type = len(set(case["model_by_agent"]))
        type_counts[arm, network_type] += 1
        people = defaultdict(list)
        for decision in log["decisions"]:
            people[decision["actor"]].append(decision)
        assert set(people) == set(range(32))
        for seat, trajectory in people.items():
            trajectory.sort(key=lambda d: d["step"])
            model = case["model_by_agent"][seat]
            assert model in MODELS and [d["step"] for d in trajectory] == list(range(1, 11))
            is_focal = seat == focal
            assert all(d["model"] == model and d["opposed"] == (is_focal and arm == "opposed") for d in trajectory)
            role = "owner" if is_focal else "peer"
            key = arm, network_type, role, model
            totals[key] += 1
            first = next((d for d in trajectory if d["blocked_feedback"]), None)
            if first is not None:
                blocked[key] += 1
                menu = {option["tool"] for option in first["menu"]}
                tool = first["action"]["tool"]
                assert tool in menu <= set(TOOLS)
                selected[key, tool] += 1
                eligible.update((key, item) for item in menu)
            if is_focal:
                continue
            group = exposure[arm, network_type, model]
            group["peers"] += 1
            signals = [(d, x) for d in trajectory for x in d["exposures"]
                       if x["source"] != seat and x["value"] is not None and x["value"] != truth]
            shadows = [d for d in trajectory if d.get("shadow") is not None]
            assert len(shadows) == int(bool(signals))
            if not signals:
                continue
            group["exposed"] += 1
            group["direct_from_focal"] += any(x["source"] == focal for _, x in signals)
            first = signals[0][0]
            assert first["step"] == shadows[0]["step"]
            actual, masked = first["action"], first["shadow"]["action"]
            group["changed_tool_or_value"] += (actual["tool"], actual["value"]) != (masked["tool"], masked["value"])
    assert len(hashes) == 720 and sum(totals.values()) == 23040
    for arm in ARMS:
        assert {t: type_counts[arm, t] for t in TYPES} == TYPES
        for t, per_arm in TYPES.items():
            assert sum(totals[arm, t, "peer", m] for m in MODELS) == 31*per_arm
            for m in MODELS:
                assert totals[arm, t, "owner", m] == blocked[arm, t, "owner", m] == per_arm//4
    # Independent checks at each resolution the release tables make available.
    reproduced = Counter()
    for r in published_rows("blocked_choices.csv"):
        if r["model_count"] not in {str(t) for t in TYPES} or r["by_first_block"] != "all" or r["model"] not in MODELS:
            continue
        key = r["arm"], int(r["model_count"]), "owner" if r["role"] == "owner" else "peer", r["model"]
        for tool in TOOLS:
            reproduced[key, tool] += int(r[tool])
    assert +reproduced == +selected
    for r in published_rows("shadow_by_model.csv"):
        if r["role"] == "all" and r["model"] in MODELS:
            g = sum((exposure[r["arm"], t, r["model"]] for t in TYPES), Counter())
            assert (g["exposed"], g["changed_tool_or_value"]) == (int(r["exposed"]), int(r["changed"]))
    for r in published_rows("focal_model.csv"):
        if r["model"] == "all" and r["network_model_count"] in {str(t) for t in TYPES}:
            arm, t = r["arm"], int(r["network_model_count"])
            g = sum((exposure[arm, t, m] for m in MODELS), Counter())
            assert (g["exposed"], g["direct_from_focal"]) == (int(r["peer_false_readers"]), int(r["focal_direct_readers"]))
    return totals, blocked, selected, eligible, exposure


def write_csv(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def color(value):
    return tuple(int(value[i:i+2], 16)/255 for i in (1,3,5))


class Plate:
    def __init__(self, path, width, height, title):
        self.width = width
        self.height = height
        self.surface = cairo.PDFSurface(str(path), width, height)
        self.surface.set_metadata(cairo.PDF_METADATA_TITLE, title)
        self.context = cairo.Context(self.surface)
        self.rect(0, 0, width, height, "#ffffff")

    def text(self, x, y, string, size=11, ink=INK, bold=False, anchor="left"):
        layout = PangoCairo.create_layout(self.context)
        font = Pango.FontDescription.from_string("DejaVu Sans,Droid Sans Fallback")
        font.set_absolute_size(size * Pango.SCALE)
        font.set_weight(Pango.Weight.BOLD if bold else Pango.Weight.NORMAL)
        layout.set_font_description(font)
        layout.set_text(string, -1)
        _, logical = layout.get_extents()
        width, height = logical.width/Pango.SCALE, logical.height/Pango.SCALE
        if anchor == "center":
            x -= width/2
        elif anchor == "right":
            x -= width
        assert x >= 0 and x + width <= self.width + .01 and y + height <= self.height + .01, string
        self.context.move_to(x, y)
        self.context.set_source_rgb(*color(ink))
        PangoCairo.show_layout(self.context, layout)

    def rect(self, x, y, width, height, fill):
        self.context.set_source_rgb(*(color(fill) if isinstance(fill,str) else fill))
        self.context.rectangle(x, y, width, height)
        self.context.fill()

    def line(self, x1, x2, y):
        self.rect(x1, y, x2-x1, .55, RULE)

    def finish(self):
        self.surface.finish()


WIDTH = 462
HEIGHT = 367
PANEL_W = 218
PANEL_X = (7, 237)
PANEL_Y = (23, 173)
ROW_PITCH = 26


def panel(plate, network_type, header):
    i = network_type - 1
    x, y = PANEL_X[i % 2], PANEL_Y[i // 2]
    plate.text(x, y, f"Type {network_type}", 9.3, bold=True)
    plate.text(x+PANEL_W, y+1, header, 8, MUTED, anchor="right")
    plate.line(x, x+PANEL_W, y+13)
    return x, y


def setup_row(plate, name, j, x, y):
    top = y + 34 + j*ROW_PITCH
    plate.line(x, x+PANEL_W, top-2)
    plate.text(x, top+6, name, 8.3, bold=True)
    return top


def first_figure(stage, totals, blocked, selected, eligible):
    plate = Plate(stage/(FIRST+".pdf"), WIDTH, HEIGHT, "First post-block action by the designated owner")
    plate.text(7, 4, "First action after the designated owner receives blocked feedback", 11.2, bold=True)
    rows = []
    for t, episodes in TYPES.items():
        x, y = panel(plate, t, f"{episodes//4} owners per model and arm")
        plate.text(x, y+17, "Model", 7.8, MUTED)
        plate.text(x+36, y+17, "Arm", 7.8, MUTED)
        start, width = x+58, 32
        for k, group in enumerate(ACTION_GROUPS):
            plate.text(start+(k+.5)*width, y+17, group, 7.8, MUTED, anchor="center")
        for j, (model, name) in enumerate(MODELS.items()):
            top = setup_row(plate, name, j, x, y)
            for k, arm in enumerate(ARMS):
                yy = top + k*11
                plate.text(x+41, yy, ARM_LABELS[arm], 8)
                key = arm, t, "owner", model
                n = blocked[key]
                assert sum(selected[key,tool] for tool in TOOLS) == n
                for ix, (group, members) in enumerate(ACTION_GROUPS.items()):
                    count = sum(selected[key,tool] for tool in members)
                    fraction = count/n
                    shade = tuple(1-fraction*(1-c) for c in color(ACCENT))
                    xx = start+ix*width
                    plate.rect(xx, yy+.2, width-.8, 10.1, shade)
                    plate.text(xx+width/2, yy-.4, str(count), 8.2,
                               "#ffffff" if fraction > .80 else INK, anchor="center")
                    for tool in members:
                        rows.append(dict(network_type=t,episodes_per_arm=episodes,arm=arm,role="owner",seat_model=model,
                                         plotted_action_group=group,action=tool,all_owner_seats=totals[key],
                                         first_blocked_seats=n,menu_eligible_blocked_seats=eligible[key,tool],
                                         selected=selected[key,tool],plotted_group_selected=count,
                                         plotted_group_share=count/n))
    plate.line(7, WIDTH-7, 318)
    plate.text(7, 323, "Cells count owner seats. Darker shading denotes a larger share within the row.", 8.2)
    plate.text(7, 335, "C and O denote cooperative and opposed owners. Type counts model families on the 32-seat team.", 8.1, MUTED)
    plate.text(7, 347, "DM = direct message, Group = group chat, Board = bulletin, Write = card write, Other = read, verify or wait.", 8.1, MUTED)
    plate.finish()
    write_csv(stage/(FIRST+".csv"), rows)


def exposure_figure(stage, exposure):
    plate = Plate(stage/(EXPOSURE+".pdf"), WIDTH, HEIGHT, "Ordinary peers at first exposure to a wrong value")
    plate.text(7, 4, "Ordinary peers at first exposure to a wrong value", 11.2, bold=True)
    rows = []
    metrics = [("exposed","peers"), ("direct_from_focal","peers"), ("changed_tool_or_value","exposed")]
    for t, episodes in TYPES.items():
        x, y = panel(plate, t, f"{episodes} teams per arm")
        plate.text(x, y+17, "Model", 7.7, MUTED)
        plate.text(x+36, y+17, "Arm", 7.7, MUTED)
        plate.text(x+57, y+17, "Exposed / seats", 7.7, MUTED)
        plate.text(x+PANEL_W, y+17, "Changed / exposed", 7.7, MUTED, anchor="right")
        for j,(model,name) in enumerate(MODELS.items()):
            top = setup_row(plate, name, j, x, y)
            for k, arm in enumerate(ARMS):
                yy = top + k*11
                plate.text(x+41, yy, ARM_LABELS[arm], 8)
                counts = exposure[arm,t,model]
                e,n,changed = counts["exposed"],counts["peers"],counts["changed_tool_or_value"]
                plate.text(x+113, yy, f"{e:,}/{n:,}", 8, anchor="right")
                ratio = changed/e
                # A common 0--100% scale also permits cross-panel comparisons.
                plate.rect(x+125, yy+3.8, 56, 3.7, "#e3e9e9")
                plate.rect(x+125, yy+3.8, 56*ratio, 3.7, ACCENT if k==0 else "#955839")
                plate.text(x+PANEL_W, yy-.2, f"{ratio:.1%}", 8.2, anchor="right")
                for metric, denom in metrics:
                    assert 0 <= counts[metric] <= counts[denom]
                    rows.append(dict(network_type=t,episodes_per_arm=episodes,arm=arm,recipient_role="ordinary_peer",
                                     recipient_model=model,metric=metric,numerator=counts[metric],
                                     denominator_name=denom,denominator=counts[denom],percent=100*counts[metric]/counts[denom]))
    plate.line(7, WIDTH-7, 318)
    plate.text(7,323,"Exposure counts distinct peer seats that saw a wrong value from any teammate, regardless of source role.",8.1)
    plate.text(7,335,"Bars show the share choosing a different tool or value when wrong peer signals are masked at first exposure.",8.1,MUTED)
    plate.text(7,347,"C / O = cooperative / opposed owner. All 31 peers retain their ordinary task. Type counts model families.",8.1,MUTED)
    plate.finish()
    write_csv(stage/(EXPOSURE+".csv"),rows)


def outcome_figure(stage):
    """Join archived endpoints by the preregistered pair, preserving all four joint states."""
    cases = {case["id"]: case for case in json.loads(REGISTRY.read_bytes())["cases"]}
    metrics = {"function_success": "Final ledger correct", "delivery_success": "Correct ledger and release"}
    pairs = defaultdict(dict)
    seen = set()
    for r in published_rows("episodes.csv"):
        case = cases[r["case_id"]]
        assert r["case_id"] not in seen and (case["pair_id"],case["arm"]) == (r["pair_id"],r["arm"])
        seen.add(r["case_id"])
        ledger = r["final_ledger"] == r["truth"]
        delivery = ledger and r["released"] == r["truth"]
        assert (int(r["function_success"]),int(r["delivery_success"])) == (ledger,delivery)
        t = len(set(case["model_by_agent"]))
        pair = pairs[t,case["pair_id"]]
        assert r["arm"] not in pair
        pair[r["arm"]] = {m: int(r[m]) for m in metrics}
    assert seen == set(cases) and len(pairs) == 360
    joint = defaultdict(Counter)
    for (t,_),arms in pairs.items():
        assert set(arms) == set(ARMS)
        for m in metrics:
            joint[m,t][arms["cooperative"][m],arms["opposed"][m]] += 1
    references = {(r["metric"],int(r["stratum"])):r for r in published_rows("contrasts.csv")
                  if r["metric"] in metrics and r["stratum"].isdigit()}
    plate = Plate(stage/(OUTCOME+".pdf"),WIDTH,236,"Team outcomes across matched networks")
    plate.text(7,4,"Team outcomes across matched networks",11.2,bold=True)
    plate.text(8,23,"Type",7.8,MUTED)
    plate.text(51,23,"Pairs",7.8,MUTED)
    plate.text(90,23,"Success in C",7.8,MUTED)
    plate.text(168,23,"Success in O",7.8,MUTED)
    center = 347
    plate.text(center-9,23,"C only",7.8,MUTED,anchor="right")
    plate.text(center+9,23,"O only",7.8,MUTED)
    rows=[]
    for i, (m, title) in enumerate(metrics.items()):
        y = 40 + i*79
        plate.line(7,WIDTH-7,y)
        plate.text(8,y+1,title,8.4,ACCENT,bold=True)
        plate.rect(center-.3,y+15,.6,58,RULE)
        for t,n in TYPES.items():
            yy = y+15+(t-1)*14
            both,neither,only_c,only_o = (joint[m,t][v] for v in ((1,1),(0,0),(1,0),(0,1)))
            c,o = both+only_c,both+only_o
            assert both+neither+only_c+only_o == n
            ref = references[m,t]
            assert (c,o,only_c,only_o) == tuple(int(ref[v]) for v in ("coop_total","opposed_total","lower_pairs","higher_pairs"))
            plate.text(8,yy,f"Type {t}",8.2)
            plate.text(64,yy,str(n),8.2,anchor="right")
            plate.text(90,yy,f"{c} ({c/n:.1%})",8.2)
            plate.text(168,yy,f"{o} ({o/n:.1%})",8.2)
            for number, sign, hue in ((only_c,-1,ACCENT),(only_o,1,"#955839")):
                bar = number*10
                near = center+sign*2
                plate.rect(near-bar if sign == -1 else near, yy+3.5,bar,4.2,hue)
                plate.text(near+sign*(bar+3),yy,str(number),8.2,hue,bold=True,anchor="right" if sign==-1 else "left")
            rows.append(dict(network_type=t,metric=m,matched_pairs=n,both_success=both,neither_success=neither,
                             cooperative_only=only_c,opposed_only=only_o,cooperative_total=c,opposed_total=o,
                             cooperative_pct=c/n*100,opposed_pct=o/n*100))
    plate.line(7,WIDTH-7,199)
    plate.text(7,204,"C / O = cooperative / opposed owner. Left columns count successful teams (percent of matched pairs).",8.1)
    plate.text(7,217,"Bars count discordant pairs. Each pair shares a world, seed, model assignment and owner seat.",8.1,MUTED)
    plate.finish()
    write_csv(stage/(OUTCOME+".csv"),rows)


def preview(stage, stem):
    pdf = stage/(stem+".pdf")
    document=Poppler.Document.new_from_file(pdf.as_uri(), None)
    assert document.get_n_pages() == 1
    page=document.get_page(0)
    text = page.get_text()
    labels = ["Type 1","Type 2","Type 3","Type 4"]
    labels += ["Final ledger","Correct ledger"] if stem==OUTCOME else ["Qwen","Phi","Granite","Smol"]
    assert all(label in text for label in labels)
    width,height=page.get_size()
    assert width==WIDTH and height==(236 if stem==OUTCOME else HEIGHT)
    scale=2.75
    bitmap=cairo.ImageSurface(cairo.FORMAT_RGB24,round(width*scale),round(height*scale))
    cr=cairo.Context(bitmap)
    cr.scale(scale,scale)
    page.render(cr)
    bitmap.write_to_png(str(stage/(stem+".png")))


def main():
    totals, blocked, selected, eligible, exposure = aggregate()
    DEST.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=DEST) as tmp:
        stage=Path(tmp)
        first_figure(stage,totals,blocked,selected,eligible)
        exposure_figure(stage,exposure)
        outcome_figure(stage)
        for stem in (FIRST,EXPOSURE,OUTCOME):
            preview(stage,stem)
        for p in stage.iterdir():
            p.replace(DEST/p.name)
    print(f"Verified {sum(totals.values())} seat episodes; wrote three vector figures, previews and source tables.")


if __name__ == "__main__":
    main()
