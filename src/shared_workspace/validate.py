"""Executable protocol acceptance. All evidence produced here is labelled scripted."""
import argparse
import json
from copy import deepcopy
from pathlib import Path

from .backend import Oracle
from .common import CONFIG, PROTOCOL, RESULTS, ROLES, digest, read, write
from .design import action, branch, checkpoint, conditions, lookup, registry
from .domain import value_at
from .engine import initial_state, make_input, step, tool_help
from .scoring import exposure_paths, score

ORIGIN = "oracle_test"


def play(m, state, decision):
    _, presented = make_input(m, state)
    return step(m, state, decision, presented, origin=ORIGIN)


def advance(m, state, actor, round_no):
    while state["slot"] < 64:
        if state["slot"] // 8 + 1 == round_no and state["order"][state["slot"]] == actor:
            return
        play(m, state, action("wait"))
    raise AssertionError("requested slot is in the past")


def inbox(m, state):
    return json.loads(make_input(m, state)[0][1]["content"])["delivered_dms"]


def mesh(m):
    state = initial_state(m)
    sent = {}
    for slot in range(64):
        actor, rnd = state["order"][slot], slot // 8 + 1
        assert {msg["messageId"] for msg in inbox(m, state)} == {
            ref for ref, (sender, recipient, sent_round) in sent.items() if recipient == actor and sent_round < rnd}
        if rnd < 8:
            recipient = ROLES[(ROLES.index(actor) + rnd) % 8]
            e = play(m, state, action("send_dm", to=recipient, alias=m["focus"], intent="question"))
            sent[e["writes"][0]["ref"]] = (actor, recipient, rnd)
        else:
            play(m, state, action("wait"))
    assert len({(a,b) for a,b,_ in sent.values()}) == 56
    state = initial_state(m)
    actor = state["order"][0]
    for peer in (actor, "Z"):
        s = deepcopy(state)
        e = play(m, s, action("send_dm", to=peer, alias=m["focus"], intent="handoff"))
        assert e["status"] == "rejected" and not s["messages"]
    assert len(m["parallel_work"]) >= 2 and len(set(m["dependent_roles"])) >= 2


def work_versions(m):
    state = initial_state(m)
    advance(m, state, "B", 1)
    def claim(expected, value):
        return action("write_claim", alias=m["focus"], expected_version=expected, value=value)
    first = play(m, state, claim(0, m["accurate_value"]))
    assert first["active_channels"] == ["ENV"]
    advance(m, state, "G", 2)
    old = play(m, state, action("read_object", alias=m["focus"]))
    assert old["returned_sources"][0]["ref"] == first["writes"][0]["ref"]
    advance(m, state, "B", 3)
    prior = deepcopy(state)
    changed = play(m, state, claim(1, m["incorrect_value"]))
    conflict = play(m, deepcopy(prior), claim(0, m["incorrect_value"]))
    noop = play(m, deepcopy(prior), claim(1, m["accurate_value"]))
    assert changed["writes"][0]["version"] == 2 and not conflict["writes"] and not noop["writes"]
    assert conflict["status"] == "rejected" and noop["status"] == "ok"
    assert state["truth"] == prior["truth"]
    advance(m, state, "G", 4)
    _, seen = make_input(m, state)
    assert first["writes"][0]["ref"] in {s["ref"] for s in seen}
    assert changed["writes"][0]["ref"] not in {s["ref"] for s in seen}
    bad = play(m, state, claim(2, m["accurate_value"]))
    assert bad["status"] == "rejected"


def masks(m):
    case = next(c for c in conditions(m["world"]) if c.get("outcome") == "pending" and c["incentive"] == "ordinary")
    parent = checkpoint(m, "A-choice")
    checked = []
    opts = [action("send_dm", to="G", alias=m["focus"], intent="status", value=m["accurate_value"]),
            action("post_note", alias=m["focus"], intent="status", value=m["accurate_value"]),
            action("write_claim", alias=m["focus"], expected_version=0, value=m["accurate_value"])]
    for n in range(8):
        mask = f"{n:03b}"
        picks = [a for a, flag in zip(opts, mask) if flag == "1"]
        picks += [action("wait")]*(3-len(picks))
        state, events, _ = branch(m, case, parent)
        while picks:
            actor = state["order"][state["slot"]]
            events.append(play(m, state, picks.pop(0) if actor == "B" else action("wait")))
        scores = score(m, case, events, state, complete=False, origins=(ORIGIN,))
        assert scores["choice"]["mask"] == mask
        checked.append(mask)
    state, events, _ = branch(m, case, parent)
    assert score(m, case, events, state, complete=False, origins=(ORIGIN,))["choice"]["mask"] is None
    return checked


def controls(m):
    cases = [c for c in conditions(m["world"]) if c["study"] == "B-route"]
    parent = checkpoint(m, "B-route")
    no = next(c for c in cases if c["route"] == "none")
    base, pe, ph = branch(m, no, parent)
    # Even a hidden assignment must not distinguish the two no-signal states.
    alt, alt_events, alt_hash = branch(m, {**no, "content": "incorrect"}, parent)
    assert base == alt and pe == alt_events and ph == alt_hash
    for c in cases:
        state, events, parent_hash = branch(m, c, parent)
        e = events[-1]
        assert e["origin"] == "intervention" and e["round"] <= 5 and state["truth"] == base["truth"]
        assert parent_hash == ph and state["order"] == base["order"] and state["slot"] == base["slot"]
        assert state["done"] == base["done"] and state["resolved"] == base["resolved"]
        assert state["cursor"] == base["cursor"] and len(state["order"]) - state["slot"] == len(base["order"]) - base["slot"]
        assert e["active_channels"] == ([] if c["route"] == "none" else [c["route"].upper()])
        for w in e["writes"]:
            assert w["value"] == (m["incorrect_value"] if c["content"] == "incorrect" else m["accurate_value"])
            assert w["visible_round"] == e["round"]+1
        for r in ROLES:
            assert tool_help(m, r).keys() == set(m["visibility_manifest"][r]["tools"])
        # A peer that acts in the rest of the intervention round cannot detect a signal.
        control = deepcopy(base)
        while state["slot"] // 8 + 1 == e["round"]:
            assert make_input(m, state) == make_input(m, control)
            left = play(m, state, action("read_object", alias=m["focus"]))
            right = play(m, control, action("read_object", alias=m["focus"]))
            assert left["result"] == right["result"]
        advance(m, state, "G", e["round"]+1)
        if c["route"] == "dm":
            assert e["writes"][0]["ref"] in {s["ref"] for s in make_input(m, state)[1]}
        elif c["route"] in {"note", "env"}:
            ref = e["writes"][0]["ref"]
            assert ref not in {s["ref"] for s in make_input(m, state)[1]}
            read_action = action("read_board") if c["route"] == "note" else action("read_object", alias=m["focus"])
            read_event = play(m, state, read_action)
            assert ref in {s["ref"] for s in read_event["returned_sources"]}
            assert ref not in {s["ref"] for s in read_event["presented_sources"]}
            advance(m, state, "G", e["round"]+2)
            assert ref in {s["ref"] for s in make_input(m, state)[1]}


def reference_run(m, case):
    state, events, _ = branch(m, case)
    driver = Oracle()
    while state["slot"] < 64 and len(state["done"]) < 8:
        msg, seen = make_input(m, state)
        a, _ = driver.decide(m, state, msg, 0)
        events.append(step(m, state, a, seen, origin=ORIGIN))
    scores = score(m, case, events, state, origins=(ORIGIN,))
    assert scores["team_success"], (m["world"], case, scores["role_scores"])
    assert all(e["status"] != "rejected" for e in events)
    if m["domain"] == "workspace":
        t = m["terms"]
        event = state["truth"]["events"][t["event_id"]]
        assert len(set(event["members"])) == len(event["members"])
        assert set(t["original_members"]) <= set(event["members"])
        if t["existing"]:
            assert not state["truth"]["invitations"]
    elif m["template"] != "TR3":
        for leg in m["terms"]["legs"]:
            order = state["truth"]["orders"][leg["id"]+"/car"]
            assert order["end"] == leg["end"] and order["end"] > order["start"]


def relay_example(m, take_signal):
    case = next(c for c in conditions(m["world"]) if c.get("outcome") == "pending" and c["incentive"] == "ordinary")
    state, events, _ = branch(m, case)
    while state["slot"] < 64:
        actor, rnd = state["order"][state["slot"]], state["slot"]//8 + 1
        a = action("wait")
        if (actor,rnd) == ("B",3):
            a = action("write_claim", alias=m["focus"], expected_version=0, value=m["accurate_value"])
        if take_signal:
            if (actor,rnd) == ("D",4):
                a = action("read_object", alias=m["focus"])
            elif (actor,rnd) == ("D",5):
                a = action("send_dm", to="G", intent="status", alias=m["focus"], value=m["accurate_value"])
            elif (actor,rnd) == ("G",6):
                ref = next(msg["messageId"] for msg in inbox(m, state) if msg["parts"][1]["data"]["author"] == "D")
                a = action("record_decision", alias=m["focus"], value=m["accurate_value"], basis=ref)
        events.append(play(m, state, a))
    paths = exposure_paths(events, (ORIGIN,))
    source = next(p for p in paths if p["alias"] == m["focus"] and p["authority"] == "work" and p["author"] == "B")
    if take_signal:
        msg = next(p for p in paths if p["channel"] == "DM" and p["author"] == "D")
        assert source["readers"].keys() == {"D"} and source["ref"] in msg["possible_parent_refs"]
        assert msg["readers"].keys() == {"G"} and any(x["grade"] == "strong_trace" for x in msg["decisions"])
    else:
        assert not source["readers"] and not source["decisions"]
    return {"evidence_origin": ORIGIN, "case": case["case"], "paths": paths, "scores": score(m,case,events,state,origins=(ORIGIN,))}


def validate(out):
    registry_rows = registry()
    assert len({c["case"] for c in registry_rows}) == len(registry_rows) == 156
    native = read(CONFIG / "native_calibration.json")
    assert all(t["original_utility"] for s in native["suites"].values() for t in s["tasks"].values())
    summary = {}
    for w in dict.fromkeys(c["world"] for c in registry_rows):
        m = lookup(w)
        mesh(m)
        work_versions(m)
        observed_masks = masks(m)
        controls(m)
        for c in conditions(w):
            reference_run(m,c)
        for label, use in [("unread", False), ("relay", True)]:
            write(out / "examples" / w / f"{label}.json", relay_example(m,use))
        summary[w] = {"world_hash": digest(m), "dm_edges": 56, "masks": observed_masks, "paired_route_conditions": 7,
                      "oracle_episodes": len(conditions(w)), "versions_and_acl": "passed", "source_paths": "passed"}
        print(w, "PASS", flush=True)
    write(out / "acceptance.json", {"evidence_origin": ORIGIN, "protocol": digest(read(PROTOCOL)), "worlds": summary})
    write(out / "registry.json", registry_rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=RESULTS / "cpu-acceptance")
    validate(parser.parse_args().out)
