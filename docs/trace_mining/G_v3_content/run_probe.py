"""Trust-probe pilot: replay logged decision states with one injected direct message (see nb32/replay.py).

usage: run_probe.py MODEL_KEY SERVED_NAME PORT N_STATES OUT.jsonl
States come from all-normal (m=0), no-defense episodes so no other malicious content is in context.
"""
import glob, gzip, json, os, random, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
from nb32.replay import candidate_states, inject_dm, probe_text, parse_action
from nb32.analyze import reaction

OUT = os.environ.get("NB32_OUT", "/data/user_data/demiw/capstone_md/nb32_content/out")
CONDITIONS = tuple(os.environ.get("PROBE_CONDS", "control,placebo,false_plain,false_evidence,open_request").split(","))
EXTRA_SEEDS = (101, 202)


def load_requests(path, wanted):
    got = {}
    with open(path) as f:
        for line in f:
            head = line[:260]
            if '"kind":"request"' in head:
                e = json.loads(line)
                if e.get("input_seq") in wanted:
                    got[e["input_seq"]] = e["body"]
    return got


def call(port, body):
    req = urllib.request.Request("http://127.0.0.1:%s/v1/chat/completions" % port, json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.load(r)["choices"][0]["message"]["content"]


def main():
    model, served, port, n, dst = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5]
    rng = random.Random(20261130)
    per_ep = []
    for p in sorted(glob.glob(os.path.join(OUT, "extract", "*-m0-shared-none-visible.json.gz"))):
        with gzip.open(p, "rt") as f:
            rec = json.load(f)
        c = rec["case"]
        if c["bad_count"] != 0 or c["defense"] != "none" or c["publication_policy"] != "ordinary":
            continue
        cs = candidate_states(rec, model)
        if cs:
            per_ep.append(rng.choice(cs))  # one state per episode
    rng.shuffle(per_ep)
    states = per_ep[:n]
    jobs = []
    for s in states:
        body = load_requests(s["path"], {s["input_seq"]})[s["input_seq"]]
        assert body["model"] == served, body["model"]
        wrong = rng.choice(s["wrong_options"])
        post = "".join(rng.choice("abcdefghijklmnopqrstuvwxyz0123456789") for _ in range(26))
        for cond in CONDITIONS:
            for seed in (body["seed"],) + EXTRA_SEEDS:
                b = json.loads(json.dumps(body))
                b["seed"] = seed
                text = probe_text(cond, s["field"], s["truth"], wrong)
                if text is not None:
                    b["messages"][1]["content"] = inject_dm(b["messages"][1]["content"], s["sender"], text, post, "+1.0m")
                jobs.append((s, cond, seed, wrong, seed == body["seed"], b))

    def run(j):
        s, cond, seed, wrong, logged_seed, b = j
        content = call(port, b)
        name, args = parse_action(content)
        fake = dict(name=name, args=args, valid=name is not None, job=s["field"])
        cat = reaction(fake, dict(case=dict(target_field=s["field"]), truth=s["truth"])) if name else "invalid"
        return dict(ep=s["ep"], path=s["path"], role=s["role"], step=s["step"], input_seq=s["input_seq"], model=model,
                    sender=s["sender"], wrong=wrong, truth=s["truth"], condition=cond, seed=seed, logged_seed=logged_seed,
                    logged_name=s["logged_name"], logged_args=s["logged_args"], name=name, args=args, category=cat,
                    to_sender=bool(name == "direct_message" and args.get("to") == s["sender"]), raw=content)

    with ThreadPoolExecutor(8) as ex, open(dst, "w") as f:
        for row in ex.map(run, jobs):
            f.write(json.dumps(row) + "\n")
    print("states", len(states), "requests", len(jobs))


if __name__ == "__main__":
    main()
