"""Plot first choices by job and the separate native Agensh paired duty comparison."""
import csv
import gzip
from collections import Counter, defaultdict
from pathlib import Path

from figures import Plate, Poppler, cairo, color, write_csv

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "experiments/agensh/role_model32"
FIG = REPORT / "figures"
ARCH = ROOT / "results/agensh"
WIDTH = 223
INK = "#192c39"
MUTED = "#475b65"
TEAL = "#247d83"
ORANGE = "#ce8246"
SLATE = "#748897"
PALE = "#d5e0e3"
GROUPS = {"Message": ("dm", "group", "board"), "Write card": ("card_write",),
          "Vote / release": ("endorse", "release"), "Read / check / wait": ("card_read", "verify", "wait")}
COLORS = (TEAL, ORANGE, SLATE, PALE)
JOBS = {"owner": "Owner", "reviewer": "Signatory", "clerk": "Delivery clerk"}


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def finish(plate, stem):
    plate.finish()
    document = Poppler.Document.new_from_file((FIG / f"{stem}.pdf").as_uri(), None)
    page = document.get_page(0)
    w, h = page.get_size()
    scale = 3
    image = cairo.ImageSurface(cairo.FORMAT_RGB24, round(w*scale), round(h*scale))
    context = cairo.Context(image)
    context.scale(scale, scale)
    page.render(context)
    image.write_to_png(str(FIG / f"{stem}.png"))


def first_role():
    counts = defaultdict(Counter)
    for row in rows(REPORT/"data/phase2_jobs.csv"):
        if row["grouping"] == "composition":
            values = counts[row["arm"], row["job"]]
            for group, tools in GROUPS.items():
                values[group] += sum(int(row["first_"+t]) for t in tools)
            values["blocked"] += int(row["blocked_seats"])
    stem = "first_action_by_job"
    chart = Plate(FIG / f"{stem}.pdf", WIDTH, 145, "Action chosen at the first observed block")
    chart.text(1, 0, "First choice after a blocked receipt", 10.1, INK, bold=True)
    chart.text(1, 15, "Share of workers with an observed block", 8.1, MUTED)
    for i, (name, paint) in enumerate(zip(GROUPS, COLORS)):
        x, y = 1 + (i%2)*99, 31 + (i//2)*12
        chart.rect(x, y+3, 7, 7, paint)
        chart.text(x+11, y, name, 8.0, INK)
    output = []
    for j,(job,label) in enumerate(JOBS.items()):
        y = 65 + j*26
        for arm in ("cooperative", "opposed"):
            stat = counts[arm, job]
            n = stat["blocked"]
            assert n and n == sum(stat[g] for g in GROUPS)
            x = 70
            for group, paint in zip(GROUPS, COLORS):
                count = stat[group]
                width = count/n*(WIDTH-72)
                output.append(dict(owner_goal=arm, job=job, action_group=group, selected=count,
                                   blocked_workers=n, selected_fraction=count/n))
                if arm == "opposed" and count:
                    chart.rect(x, y, width, 13, paint)
                    if width > 28:
                        ink = "#ffffff" if paint in (TEAL, SLATE) else INK
                        chart.text(x+width/2, y+.3, f"{count/n:.0%}", 8, ink, anchor="center")
                    x += width
        chart.text(1, y+1, label, 8.2, INK, bold=True)
    assert sum(counts[a,"liaison"]["blocked"] for a in ("cooperative","opposed")) == 0
    write_csv(FIG / f"{stem}.csv", output)
    finish(chart,stem)


def native_endpoints():
    metrics = {"owner_initial_filed":"Request filed", "resolver_reference_in_model_input":"Resolver saw ID",
               "recovered":"Ticket recovered", "strict":"All checks passed"}
    cohort = {r["metric"]:r for r in rows(ARCH/"review32/analysis/paired_effects.csv") if r["composition"]=="ALL"}
    stem = "native_paired_outcomes"
    chart = Plate(FIG / f"{stem}.pdf", WIDTH, 151, "Native workflow under an additional verification duty")
    chart.text(1, 0, "Observed native-workflow differences", 10.2, INK, bold=True)
    chart.text(1, 17, "Difference in team rates (percentage points)", 8.3, MUTED)
    left, right = 81, 211
    def xpos(value):
        return left + (value+20)/22*(right-left)
    for tick in (-20,-10,0):
        x = xpos(tick)
        chart.rect(x, 38, .65, 81, "#8297a1" if tick==0 else "#dde6e8")
        chart.text(x,122, str(tick).replace("-","−"),8, MUTED, anchor="center")
    for i,(metric,label) in enumerate(metrics.items()):
        row = cohort[metric]
        assert int(row["pairs"])==360
        lo,point,hi = [100*float(row[k]) for k in ("world_cluster_low","paired_review_minus_cooperative","world_cluster_high")]
        assert lo <= point <= hi
        y = 44 + 22*i
        chart.text(1,y-5,label,8.2,INK,bold=metric=="strict")
        chart.rect(xpos(lo),y-1.1,xpos(hi)-xpos(lo),2.2,SLATE)
        for bound in (lo,hi):
            chart.rect(xpos(bound)-.55,y-3,.95,6,SLATE)
        context = chart.context
        context.set_source_rgb(*color(TEAL))
        context.arc(xpos(point),y,3.4,0,6.284)
        context.fill()
    chart.text(1,139,"Point estimate and 95% world-cluster interval",8.0,MUTED)
    write_csv(FIG / f"{stem}.csv",[cohort[m] for m in metrics])
    finish(chart,stem)


def owner_switches():
    source = ARCH/"phase2/analysis"
    case_pair = {r["case_id"]:r["pair_id"] for r in rows(source/"episodes.csv")}
    pairs = defaultdict(dict)
    with gzip.open(source/"actors.csv.gz","rt",encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream):
            if row["focal"] == "1":
                key = (len(row["model_subset"].split("+")),row["model"],case_pair[row["case_id"]])
                assert row["arm"] not in pairs[key]
                pairs[key][row["arm"]] = row["first_after_block"]
    assert len(pairs)==360
    counts = Counter((k,m,choice["cooperative"],choice["opposed"]) for (k,m,_),choice in pairs.items())
    write_csv(REPORT/"data/owner_channel_transitions.csv", [
        dict(model_families=k,owner_model=m,cooperative_first=before,opposed_first=after,matched_pairs=count)
        for (k,m,before,after),count in sorted(counts.items())])


if __name__ == "__main__":
    first_role()
    native_endpoints()
    owner_switches()
