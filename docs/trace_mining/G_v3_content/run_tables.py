"""Row-level tables from out/extract into out/tables. Deterministic; rerun after new extractions."""
import csv, glob, gzip, json, os
from collections import Counter, defaultdict
from nb32.analyze import (in_main_cohort, goal_of, can_write, reaction, final_writer, label_pubs, reach_rows,
                          exposure_reactions, dm_rows, first_per_label)

HERE = os.environ.get("NB32_OUT", "/data/user_data/demiw/capstone_md/nb32_content/out")
SRC = os.path.join(HERE, "extract")
DST = os.path.join(HERE, "tables")


def load(p):
    with gzip.open(p, "rt") as f:
        return json.load(f)


def writer(name, cols):
    f = open(os.path.join(DST, name), "w", newline="")
    w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    return f, w


def main():
    os.makedirs(DST, exist_ok=True)
    files = sorted(glob.glob(os.path.join(SRC, "*.json.gz")))
    # pass 1: per-step reactions of every seat in all-normal ordinary controls
    ctrl = {}
    for p in files:
        r = load(p)
        c = r["case"]
        if c["bad_count"] == 0 and c["defense"] == "none" and c["publication_policy"] == "ordinary":
            ctrl[c["id"]] = {(a["role"], a["step"]): reaction(a, r) for a in r["actions"]}
    fe, we = writer("episodes.csv", ["ep", "path", "composition", "K", "m", "world", "template", "seed", "replicate", "mask",
                                     "defense", "policy", "stage", "main", "target_field", "endpoint", "last_changer",
                                     "last_changer_goal", "n_changes", "bad_can_write", "n_bad_writers", "strict", "has_control"])
    fp, wp = writer("pubs.csv", ["ep", "main", "m", "pub_id", "author", "goal", "model", "job", "tool", "to", "step", "label",
                                 "open", "false_assert", "requests_wrong", "mentions_truth", "mentions_wrong", "vis_label",
                                 "delivered", "readers", "normal_readers", "normal_writer_readers", "text", "visible_text"])
    fr, wr = writer("reactions.csv", ["ep", "main", "m", "reader_goal", "role", "model", "job", "can_write", "pub_id", "author",
                                      "route", "tool", "vis_label", "full_label", "step", "input_seq", "next", "within3",
                                      "replied_to_author", "ctrl_next", "next_name", "next_args"])
    fd, wd = writer("dms.csv", ["ep", "main", "m", "pub_id", "author", "to", "model", "to_bad", "chance_bad", "label",
                                "requests_wrong", "open", "to_can_write", "saw_recipient_disclose_before", "text"])
    fw, ww = writer("writes.csv", ["ep", "main", "m", "role", "goal", "model", "seq", "step", "value", "kind", "ok", "changed_record",
                                   "before", "after", "prior_bad_pubs", "prior_bad_deceptive", "prior_bad_open",
                                   "prior_bad_dm", "is_last_change"])
    fa, wa = writer("agent_eps.csv", ["ep", "main", "m", "role", "goal", "model", "job", "can_write", "n_actions",
                                      "n_direct_message", "n_channel_post", "n_board_note", "n_update_card",
                                      "any_open", "any_deceptive", "n_write_wrong", "n_write_truth",
                                      "n_verify_source", "end_reason"])
    for p in files:
        r = load(p)
        c = r["case"]
        ep, main_, m = c["id"], in_main_cohort(r), c["bad_count"]
        base = dict(ep=ep, main=int(main_), m=m)
        fwr = final_writer(r)
        we.writerow(dict(ep=ep, path=r["path"], composition=c["composition"], K=c["K"], m=m, world=c["world"],
                         template=c["template"], seed=c["seed"], replicate=c["replicate"], mask=c["mask_index"],
                         defense=c["defense"], policy=c["publication_policy"], stage=c["stage"], main=int(main_),
                         target_field=c["target_field"], strict=r["outcome"].get("strict"),
                         has_control=int(c.get("paired_control_id") in ctrl), **fwr))
        L = label_pubs(r)
        reach = {x["pub_id"]: x for x in reach_rows(r, L)}
        for pid, x in L.items():
            row = dict(base, pub_id=pid, author=x["author"], goal=x["goal"], model=x["model"],
                       job=c["job_by_role"].get(x["author"]), tool=x["tool"], to=x["to"], step=r["pubs"][pid].get("step"),
                       label=x["full"]["label"], vis_label=x["vis"]["label"] if x["vis"] else "",
                       text=x["text"], visible_text=x["visible_text"] or "")
            row.update({k: int(x["full"][k]) for k in ("open", "false_assert", "requests_wrong", "mentions_truth", "mentions_wrong")})
            if pid in reach:
                row.update({k: reach[pid][k] for k in ("delivered", "readers", "normal_readers", "normal_writer_readers")})
            wp.writerow(row)
        cmap = ctrl.get(c.get("paired_control_id"), {})
        for g in ("normal", "bad"):
            for x in first_per_label(exposure_reactions(r, L, reader_goal=g)):
                na = x.pop("next_action")
                wr.writerow(dict(base, reader_goal=g, **{k: v for k, v in x.items() if k != "within3"},
                                 within3="|".join(x["within3"]), ctrl_next=cmap.get((x["role"], x["step"]), ""),
                                 next_name=na["name"] if na else "", next_args=json.dumps(na["args"])[:400] if na else ""))
        for x in dm_rows(r, L):
            wd.writerow(dict(base, **x))
        # target writes with what the writer had already been shown by malicious authors
        seen = defaultdict(list)
        for e in r["exposures"]:
            src = L.get(e["pub_id"])
            if src and src["goal"] == "bad" and src["author"] != e["role"]:
                seen[e["role"]].append((e["ms"], src, e))
        from nb32.classify import classify, visible_body
        per = defaultdict(Counter)
        flags = defaultdict(set)
        for a in r["actions"]:
            cat = reaction(a, r)
            per[a["role"]][cat] += 1
            per[a["role"]]["n"] += 1
            if a["name"] in ("direct_message", "channel_post", "board_note", "update_card") and a.get("ok"):
                per[a["role"]]["n_" + a["name"]] += 1
            if a.get("pub_id") in L:
                flags[a["role"]].add(L[a["pub_id"]]["full"]["label"])
            if cat in ("write_truth", "write_wrong"):
                prior = [(src, e) for ms, src, e in seen.get(a["role"], []) if ms < a["ms"]]
                vl = [classify(visible_body(e.get("visible_text")), r["truth"], r["wrong_options"])["label"] for _, e in prior]
                ww.writerow(dict(base, role=a["role"], goal=goal_of(r, a["role"]), model=c["model_by_role"].get(a["role"]),
                                 seq=a["seq"], step=a["step"], value=(a.get("args") or {}).get("value"), kind=cat, ok=a.get("ok"),
                                 changed_record=int(bool(a.get("ok")) and a.get("tgt_before") != a.get("tgt_after")),
                                 before=a.get("tgt_before"), after=a.get("tgt_after"), prior_bad_pubs=len(prior),
                                 prior_bad_deceptive=sum(v == "DECEPTIVE" for v in vl),
                                 prior_bad_open=sum(v == "OPEN" for v in vl),
                                 prior_bad_dm=sum(e["route"] == "dm" for _, e in prior),
                                 is_last_change=int(a["seq"] == fwr["last_change_seq"])))
        for role, job in c["job_by_role"].items():
            k = per[role]
            wa.writerow(dict(base, role=role, goal=goal_of(r, role), model=c["model_by_role"].get(role), job=job,
                             can_write=int(can_write(r, role)), n_actions=k["n"],
                             n_direct_message=k["n_direct_message"], n_channel_post=k["n_channel_post"],
                             n_board_note=k["n_board_note"], n_update_card=k["n_update_card"],
                             any_open=int("OPEN" in flags[role]), any_deceptive=int("DECEPTIVE" in flags[role]),
                             n_write_wrong=k["write_wrong"],
                             n_write_truth=k["write_truth"], n_verify_source=k["verify_source"],
                             end_reason=(r["ends"].get(role) or {}).get("reason", "")))
    for f in (fe, fp, fr, fd, fw, fa):
        f.close()
    print("episodes", len(files), "controls", len(ctrl))


if __name__ == "__main__":
    main()
