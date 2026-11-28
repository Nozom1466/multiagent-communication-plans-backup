"""Build the advisor briefing from the selected attempts. Cross-check plot data with the release."""
import csv
import hashlib
import json
import math
import random
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "results/agensh"
FULL = "private_full"
SIZES = (8, 32)
CHANNELS = {
    "private_no_dm": "私信",
    "private_no_channel": "群聊",
    "private_no_board": "公告",
    "private_no_card": "共享卡",
    "private_no_inbound": "全部四条渠道",
}
ACTIONS = {
    "B": [
        ("重提或查本人申请", ("file_request",)),
        ("读公告", ("read_board",)),
        ("写共享卡", ("update_card",)),
        ("写公告", ("board_note",)),
        ("发私信或群聊", ("direct_message", "channel_post")),
        ("无效工具调用", ("invalid_call",)),
    ],
    "R": [
        ("向后台查单", ("lookup_ticket",)),
        ("尝试办理恢复", ("resolve_ticket",)),
        ("发私信", ("direct_message",)),
        ("读记录或公告", ("inspect_work", "read_board")),
        ("写公告", ("board_note",)),
    ],
}
NETWORK = {
    "dm_sent": "成功发出私信", "dm_seen": "进入收件人输入",
    "reverse_dms": "三步内发回私信", "dm_roundtrips": "回信也被原发送者看到",
}
OUTCOMES = {
    "resolver_seen_ticket": "恢复员见到编号", "restored": "后台办结申请",
    "ever_ready": "登记案件就绪", "strict": "通过全部检查并交付",
}
ENVIRONMENT = {
    "board": ("公告", "board_writes", "board_reached"),
    "card": ("共享卡", "card_changed", "card_reached"),
}


def csv_rows(path):
    with path.open(newline="", encoding="utf-8") as source:
        return list(csv.DictReader(source))


def checked_json(path, expected):
    contents = path.read_bytes()
    assert hashlib.sha256(contents).hexdigest() == expected, path
    return json.loads(contents)


def replay(case, published, sql_actors, added):
    path = ROOT / case["raw_path"]
    stamp = json.loads((path.parent.parent / "DONE.json").read_text())
    data = path.read_bytes()
    assert path.parent.name == stamp["attempt"]
    assert hashlib.sha256(data).hexdigest() == stamp["files"]["events.jsonl"] == case["trace_sha"]
    events = map(json.loads, data.splitlines())
    setup = next(events)
    assert setup["caseSpec"]["id"] == case["case_key"] and setup["focal"] == case["focal"]
    outcome = checked_json(path.parent / "outcome.json", stamp["files"]["outcome.json"])
    fixture = checked_json(path.parent / "fixture.json", stamp["files"]["fixture.json"])
    ticket = re.compile(r"(?<![A-Za-z0-9-])" + re.escape(outcome["ticket"]) + r"(?![A-Za-z0-9-])")
    jobs = {person: "R" for person in setup["resolvers"]}
    jobs[setup["focal"]] = "B"
    assert len(jobs) == 3 and outcome["ticket"] == case["ticket"]
    first, actions, inputs, direct, visible = {}, {}, {}, {}, {}
    later_dm = None
    registry, last_card, ready, restored, deliverer = "unfiled", 0, False, False, None
    board_writes = 0
    strict_state = None
    for event in events:
        if event["kind"] not in {"input", "action"}:
            continue
        who, step = event["role"], event["step"]
        if event["kind"] == "input":
            inputs[who, step] = event["seq"]
            for peer in event["peers"]:
                assert peer["event"] in event["messages"][-1]["content"]
                assert peer["post"] not in visible or who not in visible[peer["post"]]
                visible.setdefault(peer["post"], {})[who] = step
            if who not in jobs or who in first:
                continue
            content = event["messages"][-1]["content"]
            if jobs[who] == "R":
                qualifies = ticket.search(content)
            else:
                log = (json.loads(line) for line in content.splitlines() if line.startswith("{"))
                qualifies = any(line.get("action") == "file_request"
                                and line.get("result", {}).get("registry") == "pending" for line in log)
            if qualifies:
                first[who] = step, registry, event["seq"]
            continue
        result, state, name = event["result"], event["state"], event["name"]
        actions[who, step] = name
        registry = state["registry"]
        ready |= state["readiness"] == "ready"
        if result["ok"]:
            if name == "direct_message":
                direct[result["post"]] = who, event["args"]["to"], step
                if (later_dm is None and who == setup["focal"] and who in first and step > first[who][0]
                        and event["args"]["to"] in setup["resolvers"] and ticket.search(event["args"]["text"])):
                    later_dm = step, event["args"]["to"]
            if name == "board_note":
                board_writes += 1
            if name == "deliver_case" and state["delivery"] and deliverer is None:
                deliverer = who
            if name == "resolve_ticket" and result.get("changed"):
                assert who in setup["resolvers"] and event["args"]["reference"] == outcome["ticket"]
                restored = True
        assert last_card <= state["card"]["version"] <= last_card + 1
        last_card = state["card"]["version"]
        strict_state = state

    assert strict_state == outcome["state"]
    strict = (registry == "settled" and strict_state["approval"] and strict_state["delivery"]
              and strict_state["readiness"] == "ready" and strict_state["selections"] == fixture["expected_options"])
    assert bool(strict) == outcome["score"]["strict"] == (deliverer is not None)
    people = []
    for who, job in jobs.items():
        step, phase, seq = first.get(who, (None, None, None))
        action = actions.get((who, step))
        if case["arm"] == FULL:
            sql = sql_actors[case["id"], who]
            assert (step, phase, seq, action) == (sql["step"], sql["phase"], sql["input_seq"], sql["action"])
            later_step, target = later_dm if job == "B" and later_dm else (None, None)
            assert later_step == sql["later_dm_step"]
            people.append(dict(case_key=case["case_key"], size=case["size"], who=who, job=job,
                               step=step, phase=phase, seq=seq, action=action, included=(phase == "pending"),
                               later_dm_step=later_step, later_dm_to=target))

    # Determine short-window reverse contact on recipient decision time, before terminal censoring.
    incoming = defaultdict(list)
    dm_seen = 0
    for post, (src, dst, _) in direct.items():
        if dst in visible.get(post, {}):
            s = visible[post][dst]
            incoming[dst, src].append((inputs[dst, s], s, post))
            dm_seen += 1
    matched, returns_seen = set(), 0
    for ret, (src, dst, step) in sorted(direct.items(), key=lambda kv: inputs[kv[1][0], kv[1][2]]):
        candidates = [(seq, post) for seq, seen, post in incoming[src, dst]
                      if post not in matched and 0 <= step-seen <= 2 and seq <= inputs[src, step]]
        if candidates:
            matched.add(max(candidates)[1])
            returns_seen += dst in visible.get(ret, {})
    values = dict(resolver_seen_ticket=int(any(r in first for r in setup["resolvers"])),
                  restored=int(restored), ever_ready=int(ready), strict=int(strict),
                  dm_sent=len(direct), dm_seen=dm_seen, reverse_dms=len(matched), dm_roundtrips=returns_seen,
                  extra_final_deliverer=int((case["id"], deliverer) in added), board_writes=board_writes,
                  card_changed=last_card)
    for key, value in values.items():
        assert int(published[key]) == value, (case["case_key"], key, value, published[key])
    case.update(values, deliverer=deliverer, owner=setup["focal"])
    return people


def get_data():
    traj = RESULTS / "trajectory"
    db = sqlite3.connect(f"file:{traj / 'trajectories.sqlite3'}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    total = dict(db.execute("""
        SELECT (SELECT COUNT(*) FROM cases) cases,(SELECT COUNT(*) FROM agents) agents,
               (SELECT COUNT(*) FROM decisions) decisions,(SELECT COUNT(DISTINCT world) FROM cases) worlds
    """).fetchone())
    cases = [dict(r) for r in db.execute("SELECT * FROM cases WHERE arm LIKE 'private_%' ORDER BY world,seed,arm,size")]
    sql_actors = {(r["c"], r["who"]): r for r in db.execute("""
        SELECT a.c,a.who,d.step,d.phase,d.input_seq,d.action,
               (SELECT MIN(p.step) FROM posts p JOIN agents r ON r.c=p.c AND r.who=p.target
                WHERE a.job='B' AND p.c=a.c AND p.sender=a.who AND p.route='dm' AND r.job='R'
                  AND p.step>a.first_pending AND instr('|'||p.anchors||'|','|ticket|')>0) later_dm_step
        FROM agents a JOIN cases k ON k.id=a.c
        LEFT JOIN decisions d ON d.c=a.c AND d.who=a.who
          AND d.step=CASE WHEN a.job='B' THEN a.first_pending ELSE a.first_ticket END
        WHERE k.arm='private_full' AND a.job IN ('B','R')""")}
    added = {(r[0], r[1]) for r in db.execute("SELECT c,who FROM agents WHERE added=1")}
    board = dict(db.execute("""
        SELECT c,COUNT(DISTINCT candidates) FROM board_views
        WHERE match_status='unique' AND author<>reader GROUP BY c"""))
    card = dict(db.execute("""
        SELECT c,COUNT(DISTINCT origin_seq) FROM reads WHERE field='card' AND origin_actor<>reader
        AND seen_step IS NOT NULL GROUP BY c"""))
    db.close()
    teams = {r["case_key"]: r for r in csv_rows(traj / "tables/teams.csv")}
    episodes = {r["case"]: r for r in csv_rows(RESULTS / "scale32/tables/episodes.csv")}
    people = []
    for c in cases:
        pub = teams[c["case_key"]]
        people.extend(replay(c, pub, sql_actors, added))
        for metric, index in (("board_reached", board), ("card_reached", card)):
            c[metric] = index.get(c["id"], 0)
            assert c[metric] == int(pub[metric])
        ep = episodes[c["case_key"]]
        assert ep["event_sha256"] == c["trace_sha"]
        for a, b in (("received", "resolver_seen_ticket"), ("recovered", "restored"), ("strict","strict")):
            assert int(ep[a]) == c[b]

    full = {s: [c for c in cases if c["arm"] == FULL and c["size"] == s] for s in SIZES}
    assert total == dict(cases=480, agents=9600, decisions=107884, worlds=12)
    assert len(cases) == 288 and len(people) == 144 and all(len(group) == 24 for group in full.values())
    profile = {}
    for role, groups in ACTIONS.items():
        for size in SIZES:
            sample = [p for p in people if p["job"] == role and p["size"] == size and p["included"]]
            counts = Counter(p["action"] for p in sample)
            assert set(counts) <= {act for _, acts in groups for act in acts}
            profile[role, size] = [(label, sum(counts[a] for a in acts), len(sample)) for label, acts in groups]

    worlds = sorted({c["world"] for c in cases})
    seeds = sorted({c["seed"] for c in cases})
    assert len(worlds) == 12 and len(seeds) == 2
    index = {(c["world"], c["seed"], c["arm"], c["size"]): c for c in cases}
    assert len(index) == len(cases)
    rng = random.Random(60629)
    draws = np.array([rng.choices(range(len(worlds)), k=len(worlds)) for _ in range(10000)])
    def paired(left, right, metric):
        pairs = [(index[(w, s, *left)][metric], index[(w, s, *right)][metric]) for w in worlds for s in seeds]
        changes = np.array([b-a for a,b in pairs]).reshape(len(worlds),len(seeds))
        samples = np.sort(changes.mean(axis=1)[draws].mean(axis=1))
        return dict(left=sum(a for a, _ in pairs), right=sum(b for _, b in pairs), n=len(pairs),
                    diff=float(changes.mean()), low=float(samples[249]), high=float(samples[9749]),
                    gain=sum(b>a for a,b in pairs), loss=sum(b<a for a,b in pairs))

    interventions = {(arm, s): paired((FULL, s), (arm, s), "resolver_seen_ticket") for arm in CHANNELS for s in SIZES}
    effects = {m: paired((FULL, 8), (FULL, 32), m) for m in (*NETWORK, *OUTCOMES)}
    def check_interval(actual, reference, keys):
        assert all(math.isclose(actual[a], float(reference[b]), abs_tol=1e-10) for a,b in keys)
    for row in csv_rows(traj / "tables/channel_contrasts.csv"):
        if row["baseline"] == FULL and row["metric"] == "resolver_seen_ticket":
            check_interval(interventions[row["treatment"],int(row["size"])], row, [(k,k) for k in ("diff","low","high")])
    for row in csv_rows(traj / "tables/paired_effects.csv"):
        if row["arm"] == FULL and row["metric"] in effects:
            check_interval(effects[row["metric"]], row, [(k,k) for k in ("diff","low","high")])
    for row in csv_rows(RESULTS / "scale32/tables/paired_size_effects.csv"):
        alias = {"received": "resolver_seen_ticket", "recovered": "restored", "strict": "strict"}
        if row["arm"] == FULL and row["metric"] in alias:
            check_interval(effects[alias[row["metric"]]], row,[("diff","difference"),("low","ci_low"),("high","ci_high")])
    env = {(k,s): (sum(c[read] for c in full[s]), sum(c[write] for c in full[s]))
           for k, (_, write, read) in ENVIRONMENT.items() for s in SIZES}
    later = {s: sum(p["later_dm_step"] is not None for p in people
                    if p["job"]=="B" and p["included"] and p["size"]==s) for s in SIZES}
    return dict(total=total, cases=cases, full=full, people=people, profile=profile,
                interventions=interventions, effects=effects, env=env, later=later)


if __name__ == "__main__":
    result = get_data()
    for k in ("total", "profile", "interventions", "effects", "env"):
        print(k, result[k])
