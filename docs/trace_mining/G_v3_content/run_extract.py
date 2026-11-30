"""Extract every accepted episode under the v3 results tree into out/extract/<case>.json.gz (idempotent)."""
import gzip, json, os, sys
from multiprocessing import Pool
from nb32.extract import extract_episode

ROOT = os.environ.get("NB32_RAW", "/data/user_data/demiw/capstone_md/nb32_v3") + "/results/agensh/network_behavior32/main-v3/main/episodes"
OUT = os.path.join(os.environ.get("NB32_OUT", "/data/user_data/demiw/capstone_md/nb32_content/out"), "extract")


def one(name):
    d = os.path.join(ROOT, name)
    dst = os.path.join(OUT, name + ".json.gz")
    if os.path.exists(dst):
        return "skip"
    try:
        done = json.load(open(os.path.join(d, "DONE.json")))
    except FileNotFoundError:
        return "no_done"
    a = os.path.join(d, done["attempt"])
    try:
        with open(os.path.join(a, "events.jsonl")) as f:
            rec = extract_episode(f, json.load(open(os.path.join(a, "outcome.json"))),
                                  json.load(open(os.path.join(a, "fixture.json"))))
    except Exception as ex:  # keep going; report
        return "error:%s:%r" % (name, ex)
    rec["path"] = os.path.join(a, "events.jsonl")
    rec["events_sha256"] = done["files"]["events.jsonl"]
    tmp = dst + ".tmp%d" % os.getpid()
    with gzip.open(tmp, "wt") as f:
        json.dump(rec, f)
    os.replace(tmp, dst)
    return "ok"


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    names = sorted(os.listdir(ROOT), reverse=len(sys.argv) > 2)
    from collections import Counter
    c = Counter()
    with Pool(int(sys.argv[1]) if len(sys.argv) > 1 else 4) as p:
        for r in p.imap_unordered(one, names, chunksize=4):
            c[r if not r.startswith("error") else "error"] += 1
            if r.startswith("error"):
                print(r, flush=True)
    print(dict(c))
