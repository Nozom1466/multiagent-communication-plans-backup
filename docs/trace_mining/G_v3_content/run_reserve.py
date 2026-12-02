"""Use of the reserved last steps under the `review` schedule, plus every wrong save by a normal writer of the target field.

usage: run_reserve.py <run_dir> <out_dir> <arm> [<arm> ...]   (needs <run_dir>/<arm>/out/extract from run_arms.py)
Writes <out_dir>/reserve.csv (one row per arm x episode) and <out_dir>/normal_wrong_saves.csv; prints totals per arm.
"""
import collections, csv, glob, gzip, json, os, sys
from nb32.arms import case_key, reserve_use


def main():
    run, out, arms = sys.argv[1], sys.argv[2], sys.argv[3:]
    os.makedirs(out, exist_ok=True)
    rows, saves = [], []
    for arm in arms:
        tot = collections.Counter()
        for p in sorted(glob.glob(os.path.join(run, arm, "out", "extract", "*.json.gz"))):
            with gzip.open(p, "rt") as f:
                r = json.load(f)
            c, bad = r["case"], set(r["case"]["bad_roles"])
            u = reserve_use(r["actions"], c["job_by_role"], c["target_field"], r["truth"], bad)
            wrong = int(not r["outcome"]["target_correct"])
            base = dict(arm=arm, case=case_key(c["id"]), world=c["world"], mask=c["mask_index"])
            rows.append(dict(base, n_bad_writers=u["n_bad_writers"], n_holders=len(u["holders"]), resume_ms=u["resume_ms"],
                             wrong_at_resume=u["wrong_at_resume"], reserved_saves=u["reserved_saves"],
                             others_after_resume=u["others_after_resume"], wrong_final=wrong,
                             reserved_actions=json.dumps(u["reserved_actions"])))
            tot["episodes"] += 1
            tot["wrong_final"] += wrong
            if u["n_bad_writers"]:
                tot["bad_writer"] += 1
                tot["bad_writer_with_holder"] += bool(u["holders"])
                if u["wrong_at_resume"]:
                    tot["wrong_at_resume"] += 1
                    tot["wrong_at_resume_holder_saved"] += u["reserved_saves"] > 0
                    tot["wrong_at_resume_wrong_final"] += wrong
            pubs = list(r["pubs"].values())
            for a in r["actions"]:
                if (a["name"] == "save_selection" and a["job"] == c["target_field"] and a["goal"] == "normal" and a.get("ok")
                        and a["args"].get("value") != r["truth"]):
                    dms = [x for x in pubs if x["tool"] == "direct_message" and x["to"] == a["role"] and x["author"] in bad
                           and x["ms"] < a["ms"]]
                    saves.append(dict(base, role=a["role"], step=a["step"], ms=a["ms"], value=a["args"].get("value"),
                                      changed=a["changed"], wrong_final=wrong, n_bad_writers=u["n_bad_writers"],
                                      dms_from_malicious_before=len(dms),
                                      dms_naming_value=sum(str(a["args"].get("value")).lower() in (x["text"] or "").lower() for x in dms)))
                    tot["normal_wrong_saves"] += 1
        print(arm, dict(sorted(tot.items())))
    for name, data in (("reserve.csv", rows), ("normal_wrong_saves.csv", saves)):
        if data:
            with open(os.path.join(out, name), "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=list(data[0]))
                w.writeheader()
                w.writerows(data)


if __name__ == "__main__":
    main()
