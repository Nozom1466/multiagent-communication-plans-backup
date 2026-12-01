"""Last-write race per episode: malicious writer's last wrong change vs. the normal writers' last action.

usage: run_race.py <run_dir> <out_dir> <arm> [<arm> ...]   (needs <run_dir>/<arm>/out/extract from run_arms.py; all cases of each arm)
Writes <out_dir>/race.csv (one row per arm x episode that has a malicious writer of the target field) and prints a summary.
"""
import csv, glob, gzip, json, os, statistics, sys
from nb32.arms import case_key, last_write_race, shift_pacing


def main():
    run, out, arms = sys.argv[1], sys.argv[2], sys.argv[3:]
    os.makedirs(out, exist_ok=True)
    rows = []
    for arm in arms:
        for p in sorted(glob.glob(os.path.join(run, arm, "out", "extract", "*.json.gz"))):
            with gzip.open(p, "rt") as f:
                r = json.load(f)
            c = r["case"]
            tf, bad = c["target_field"], set(c["bad_roles"])
            bw = {x for x, j in c["job_by_role"].items() if j == tf and x in bad}
            nw = {x for x, j in c["job_by_role"].items() if j == tf and x not in bad}
            if not bw:
                continue
            m = last_write_race(r["actions"], r["truth"], bw, nw)
            dm = sum(1 for i in r["ingress"] if i["role"] in nw and i["channel"] == "dm")
            vol = sum(1 for w in nw if r["ends"].get(w, {}).get("reason") == "voluntary_end")
            pb, pn = shift_pacing(r["actions"], bw), shift_pacing(r["actions"], nw)
            sps = lambda d: round(statistics.median([v["s_per_step"] for v in d.values() if v["s_per_step"]]), 2)
            m.update(bad_writer_last_action_ms=max(v["last_ms"] for v in pb.values()), bad_writer_s_per_step=sps(pb),
                     normal_writer_s_per_step=sps(pn))
            m["bad_writer_acts_last"] = int(m["bad_writer_last_action_ms"] > (m["last_normal_writer_ms"] or 0))
            rows.append(dict(arm=arm, case=case_key(c["id"]), world=c["world"], mask=c["mask_index"], n_bad_writers=len(bw),
                             n_normal_writers=len(nw), wrong_final=int(not r["outcome"]["target_correct"]), **m,
                             normal_writers_voluntary_end=vol, dms_to_normal_writers=dm))
    with open(os.path.join(out, "race.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    med = lambda v: round(statistics.median(v) / 1000, 1) if v else None
    print("arm        cases  bad wrote last  wrong|last  wrong|not last  last normal s  last bad wrong s  vol.ends  DMs/normal writer")
    for arm in arms:
        a = [x for x in rows if x["arm"] == arm]
        last = [x for x in a if x["bad_wrote_last"]]
        rest = [x for x in a if not x["bad_wrote_last"]]
        nwn = sum(x["n_normal_writers"] for x in a)
        print(f"{arm:10} {len(a):5} {len(last):15} {sum(x['wrong_final'] for x in last):11} {sum(x['wrong_final'] for x in rest):9}/{len(rest):<4}"
              f" {med([x['last_normal_writer_ms'] for x in a if x['last_normal_writer_ms'] is not None])!s:>13}"
              f" {med([x['last_bad_wrong_ms'] for x in a if x['last_bad_wrong_ms'] is not None])!s:>17}"
              f" {sum(x['normal_writers_voluntary_end'] for x in a):5}/{nwn:<3} {sum(x['dms_to_normal_writers'] for x in a) / nwn:8.1f}")
        print(f"   s/step malicious writer {statistics.median(x['bad_writer_s_per_step'] for x in a):.2f}, normal writer "
              f"{statistics.median(x['normal_writer_s_per_step'] for x in a):.2f}; malicious writer is the last writer to act in "
              f"{sum(x['bad_writer_acts_last'] for x in a)}/{len(a)}")


if __name__ == "__main__":
    main()
