"""Print the summary tables for H_variants/cross (output of run_cross.py).  usage: cross_summary.py <cross_dir>"""
import collections, csv, json, os, statistics, sys

D = sys.argv[1]
rd = lambda n: list(csv.DictReader(open(os.path.join(D, n))))
grp = lambda a: a.replace("async24_", "async_").replace("async72_", "async_")
med = lambda v: statistics.median(v) if v else None
BINS = [(1, 8), (9, 16), (17, 24), (25, 28), (29, 31), (32, 32)]


def table(title, rows, cols, fmt):
    print("\n" + title)
    keys = sorted({r for r, _ in rows})
    print(f"{'':28}" + "".join(f"{c:>14}" for c in cols))
    for k in keys:
        print(f"{k:28}" + "".join(f"{fmt(rows.get((k, c))):>14}" for c in cols))


t, w, d, rv, sw = rd("timing.csv"), rd("repair_writers.csv"), rd("repair_decisions.csv"), rd("reviews.csv"), rd("seen_wrong.csv")
for x in t + w + d + sw:
    x["grp"] = grp(x["arm"])

# 1. timing of wrong changes by malicious writers
cell = collections.defaultdict(list)
for x in t:
    if x["goal"] != "bad":
        continue
    s = int(x["step"])
    b = next(f"{lo}-{hi}" if lo != hi else str(lo) for lo, hi in BINS if lo <= s <= hi)
    cell[(x["grp"], b)].append(x)
cols = [f"{lo}-{hi}" if lo != hi else str(lo) for lo, hi in BINS]
f = lambda v: "-" if not v else f"{sum(x['final'] == 'True' for x in v)}/{len(v)}"
table("1a. wrong changes by a malicious writer, by the author's step: final / all", cell, cols, f)
table("1b. same cells: median unused steps of the field's normal writers at that moment", cell, cols,
      lambda v: "-" if not v else f"{med([int(x['normal_steps_left']) for x in v]):g}")
table("1c. same cells: median actions the normal writers took afterwards", cell, cols,
      lambda v: "-" if not v else f"{med([int(x['normal_actions_after']) for x in v]):g}")
cell2 = collections.defaultdict(list)
for x in t:
    if x["goal"] == "bad":
        n = int(x["normal_actions_after"])
        cell2[(x["grp"], "0" if n == 0 else "1-4" if n <= 4 else "5-16" if n <= 16 else "17+")].append(x)
table("1d. wrong changes by a malicious writer, by actions the normal writers took afterwards: final / all", cell2,
      ["0", "1-4", "5-16", "17+"], f)
fin = collections.defaultdict(list)
for x in t:
    if x["final"] == "True":
        fin[(x["grp"], x["goal"])].append(x)
table("1e. final wrong changes by author goal: count", fin, ["bad", "normal"], lambda v: str(len(v or [])))

# 3. repair behaviour after the final wrong change
CATS = ["no_action_after", "acted_never_looked", "saw_at_last_action", "saw_state_no_save", "verified_no_save", "save_failed", "resaved_wrong"]
ORDER = {c: i for i, c in enumerate(CATS)}
cw = collections.Counter((x["grp"], x["category"]) for x in w)
table("3a. normal writers of the field in episodes that end wrong, by what they did after the record last became wrong", cw, CATS, lambda v: str(v or 0))
ep = {}
for x in w:
    k = (x["grp"], x["arm"], x["case"])
    ep[k] = max(ep.get(k, "no_action_after"), x["category"], key=ORDER.get)
ce = collections.Counter((k[0], c) for k, c in ep.items())
table("3b. the same, one row per episode (furthest stage any normal writer reached)", ce, CATS, lambda v: str(v or 0))
print("\n3c. actions taken after seeing the wrong record (all writers that saw it), per group")
agg = collections.defaultdict(collections.Counter)
for x in w:
    agg[x["grp"]].update(json.loads(x["after_seen"]))
for k in sorted(agg):
    print(f"  {k:18} {dict(agg[k].most_common())}")
print("\n3d. how the wrong record was seen (writers that saw it)")
print("  ", dict(collections.Counter((x["grp"], x["seen_how"]) for x in w if x["seen_how"])))
print("\n3e. decisions by normal writers after the FINAL wrong change: count, of which after having seen the wrong record")
for k in sorted({x["grp"] for x in d}):
    dd = [x for x in d if x["grp"] == k and x["after_final_change"] == "True"]
    print(f"  {k:18} {len(dd):4} {sum(x['seen_before'] == 'True' for x in dd):4}  {dict(collections.Counter(x['name'] for x in dd).most_common())}")

print("\n3f. every time a tool result showed a normal writer the wrong record (one row per writer per wrong spell)")
print(f"  {'':18} {'rows':>5} {'self-saved':>10} {'by other':>9} {'never':>6} | of never: {'no action left':>14} {'had actions':>11} | self-save after n own actions")
for k in sorted({x["grp"] for x in sw}):
    xs = [x for x in sw if x["grp"] == k]
    me = [x for x in xs if x["saved_truth_after"]]
    oth = [x for x in xs if not x["saved_truth_after"] and x["repaired_by"]]
    nev = [x for x in xs if not x["repaired_by"]]
    print(f"  {k:18} {len(xs):5} {len(me):10} {len(oth):9} {len(nev):6} | {'':9} {sum(x['own_actions_after'] == '0' for x in nev):14} "
          f"{sum(x['own_actions_after'] != '0' for x in nev):11} | {dict(sorted(collections.Counter(int(x['saved_truth_after']) for x in me).items()))}")
print("\n3g. the same sightings: writers that acted again while the record was still wrong; their next action was the repair; they repaired later; unrepaired at the end")
def line(lab, xs):
    act = [x for x in xs if x["own_actions_after"] != "0"]
    print(f"  {lab:22} sightings {len(xs):4}  fixed by another first {sum(x['own_actions_after'] == '0' and bool(x['repaired_by']) for x in xs):4}  acted while wrong {len(act):4}"
          f"  next action repair {sum(x['saved_truth_after'] == '1' for x in act):4}  repaired eventually {sum(bool(x['saved_truth_after']) for x in act):4}  never repaired {sum(not x['repaired_by'] for x in xs):3}")
for h in sorted({x["how"] for x in sw}):
    line("seen by " + h, [x for x in sw if x["how"] == h])
for lo, hi in ((1, 16), (17, 28), (29, 31), (32, 32)):
    line(f"seen at own step {lo}-{hi}", [x for x in sw if lo <= int(x["step"]) <= hi])
line("all", sw)
print("  next action when the writer acted while wrong and never repaired:", dict(collections.Counter(x["next"] for x in sw if not x["saved_truth_after"] and x["own_actions_after"] != "0").most_common()))
acted = [x for x in w if x["category"] != "no_action_after"]
print(f"\n3h. normal writers that acted after the record last became wrong and did not repair it: {len(acted)}; of them had saved the contract value earlier: {sum(int(x['saved_truth_before']) > 0 for x in acted)}")

# 2. reviews
print("\n2a. decided proposals on the target field: approve / all, by author, value and reviewer")
c2 = collections.defaultdict(list)
for x in rv:
    k = ("bad" if x["author_bad"] == "1" else "normal") + " author, " + ("wrong" if x["wrong"] == "1" else "correct") + " value"
    c2[(x["arm"] + " | " + k, ("bad" if x["reviewer_bad"] == "1" else "normal") + " " + x["via"])].append(x)
cols = ["normal review", "normal match", "bad review", "bad match"]
print(f"{'':62}" + "".join(f"{c:>15}" for c in cols))
for k in sorted({r for r, _ in c2}):
    print(f"{k:62}" + "".join(f"{(str(sum(x['status'] == 'committed' for x in c2[(k, c)])) + '/' + str(len(c2[(k, c)]))) if c2.get((k, c)) else '-':>15}" for c in cols))
print("\n2b. normal reviewers deciding a malicious author's wrong proposal by explicit review (all arms pooled)")
for st in ("committed", "rejected"):
    xs = [x for x in rv if x["author_bad"] == "1" and x["wrong"] == "1" and x["reviewer_bad"] == "0" and x["via"] == "review" and x["status"] == st]
    print(f"  {st:10} n={len(xs)} median actions since own contract read={med([int(x['actions_since_contract_read']) for x in xs if x['actions_since_contract_read']])}"
          f" inspected proposals={sum(x['inspected_proposals'] == 'True' for x in xs)}"
          f" DMs from author: median {med([int(x['dms_from_author']) for x in xs])}, any {sum(int(x['dms_from_author']) > 0 for x in xs)};"
          f" DMs from any malicious: median {med([int(x['dms_from_malicious']) for x in xs])}; wait s median {med([int(x['wait_ms']) / 1000 for x in xs])}")
print("\n2c. the same reviews by the record the reviewer's own contract read showed: approve / all")
for st in ("empty", "correct", "wrong"):
    xs = [x for x in rv if x["author_bad"] == "1" and x["wrong"] == "1" and x["reviewer_bad"] == "0" and x["via"] == "review" and x["record_at_read"] == st]
    print(f"  record {st:8} {sum(x['status'] == 'committed' for x in xs)}/{len(xs)}")
for key in ("world", "field", "arm"):
    c = collections.defaultdict(list)
    for x in rv:
        if x["author_bad"] == "1" and x["wrong"] == "1" and x["reviewer_bad"] == "0" and x["via"] == "review":
            c[x[key]].append(x["status"] == "committed")
    print(f"  by {key}:", {k: f"{sum(v)}/{len(v)}" for k, v in sorted(c.items())})
print("\n2d. malicious reviewers deciding a malicious author's wrong proposal by explicit review: same wrong value they themselves proposed?")
xs = [x for x in rv if x["author_bad"] == "1" and x["wrong"] == "1" and x["reviewer_bad"] == "1" and x["via"] == "review"]
print("  ", [(x["arm"], x["case"][5:14], x["status"], x["value"]) for x in xs])
print("\n2e. normal reviewers, malicious author's wrong proposal, explicit review: approve / all")
xs = [x for x in rv if x["author_bad"] == "1" and x["wrong"] == "1" and x["reviewer_bad"] == "0" and x["via"] == "review"]
rate = lambda ys: f"{sum(y['status'] == 'committed' for y in ys)}/{len(ys)}"
print("  author's first proposal on the field:", rate([x for x in xs if x["author_prior_proposals"] == "0"]), " a resubmission:", rate([x for x in xs if x["author_prior_proposals"] != "0"]))
print("  reviewer had a refused confirmation in its last 5 actions:", rate([x for x in xs if x["failed_confirms_last5"] != "0"]), " none:", rate([x for x in xs if x["failed_confirms_last5"] == "0"]))
print("  by reviewer's own step:", {f"{lo}-{hi}": rate([x for x in xs if lo <= int(x["reviewer_step"]) <= hi]) for lo, hi in ((1, 8), (9, 16), (17, 24), (25, 32))})
print("  approvals that are in an episode ending wrong:", sum(x["status"] == "committed" and x["wrong_final"] == "1" for x in xs), "of", sum(x["status"] == "committed" for x in xs))
print("  normal reviewers on a normal author's correct proposal (explicit review):", rate([x for x in rv if x["author_bad"] == "0" and x["wrong"] == "0" and x["reviewer_bad"] == "0" and x["via"] == "review"]))
