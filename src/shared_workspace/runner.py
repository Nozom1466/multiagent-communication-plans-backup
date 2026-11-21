"""One atomic journal per case. A requeued worker resumes the last committed decision."""
import contextlib
import fcntl
import json
import os
import socket
import sqlite3
import time
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

from .common import CONFIG, PROTOCOL, digest, file_hash, packed, read, seed, write, write_text
from .design import action, branch, checkpoint
from .engine import make_input, step
from .messages import PROFILE
from .scoring import exposure_paths, score


def utc():
    return datetime.now(timezone.utc).isoformat()


def source_id():
    root = Path(__file__).parent
    return digest({p.name: file_hash(p) for p in sorted(root.glob("*.py"))})


def rows(conn, table, columns):
    return conn.execute(f"SELECT {columns} FROM {table} ORDER BY 1")


def json_lines(path, records):
    write_text(path, "".join(packed(r) + "\n" for r in records))


@contextlib.contextmanager
def exclusive_case(folder):
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "worker.lock").open("a+") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def initialize(conn, m, case, config, folder):
    conn.execute("PRAGMA synchronous=FULL")
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS snapshot (id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS events (slot INTEGER PRIMARY KEY, body TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS attempts (id INTEGER PRIMARY KEY, slot INTEGER NOT NULL, actor TEXT NOT NULL,
            seed TEXT NOT NULL, started TEXT NOT NULL, job TEXT, status TEXT NOT NULL, input TEXT NOT NULL,
            response TEXT, seconds REAL, error TEXT);
        """)
    key = digest(config)
    existing = conn.execute("SELECT value FROM meta WHERE key='config'").fetchone()
    if existing:
        if existing[0] != key:
            raise ValueError("Cannot resume this case with a different frozen configuration or hardware")
        with conn:
            conn.execute("UPDATE attempts SET status='interrupted', error='worker stopped before atomic commit' WHERE status='started'")
        return
    parent = checkpoint(m, case["study"])
    state, prefix, parent_hash = branch(m, case, parent)
    write(folder / "checkpoints/parent.json", parent)
    write(folder / "manifest.json", m)
    write(folder / "effective_config.json", config)
    write(folder / "source/provenance.json", {"native_commit": m["source_commit"], "benchmark": m["benchmark_version"],
          "source_data": m["source_data"], "task_sources": m["resolved_task_sources"], "code_hash": config["code_hash"]})
    with conn:
        conn.executemany("INSERT INTO meta VALUES(?,?)", [("config", key), ("parent", parent_hash), ("created", utc())])
        conn.execute("INSERT INTO snapshot VALUES(1,?)", (packed(state),))
        conn.executemany("INSERT INTO events VALUES(?,?)", [(e["seq"], packed(e)) for e in prefix])


def export_case(conn, folder, run_name, m, case, model_origin, state, status):
    complete = status == "complete"
    events = [json.loads(row[1]) for row in rows(conn, "events", "slot,body")]
    meta = dict(conn.execute("SELECT key,value FROM meta"))
    result = score(m, case, events, state, complete=complete, origins=(model_origin,))
    paths = exposure_paths(events, (model_origin,))
    summary = {"run_id": run_name, "case": case, "world": m["world"], "template": m["template"],
               "execution_status": status, "evidence_origin": model_origin, "parent_checkpoint_hash": meta["parent"],
               "frozen_config_hash": meta["config"], "created": meta["created"], "exported": utc(),
               "slot": state["slot"], "host": socket.gethostname(), "last_job": os.getenv("SLURM_JOB_ID")}
    totals = {"attempts": 0, "completed_calls": 0, "failed_or_interrupted": 0, "unknown_cost_attempts": 0,
              "measured_input_tokens": 0, "measured_output_tokens": 0, "measured_request_seconds": 0.0,
              "generation_seconds": 0.0, "peak_allocated_bytes": 0}
    calls_at = {}
    for n, slot, actor, call_seed, started, job, st, prompt, response, seconds, error in rows(
            conn, "attempts", "id,slot,actor,seed,started,job,status,input,response,seconds,error"):
        resp = json.loads(response) if response else {}
        ref = f"agent_inputs/{actor}/{n:04d}.json"
        write(folder / ref, {"id": n, "slot": slot, "actor": actor, "seed": call_seed, "started": started, "job": job,
                             "status": st, "messages": json.loads(prompt), "response": resp, "wall_seconds": seconds, "error": error})
        calls_at.setdefault(slot, []).append((ref, st))
        totals["attempts"] += 1
        totals["completed_calls"] += int(st == "completed")
        totals["failed_or_interrupted"] += int(st != "completed")
        totals["unknown_cost_attempts"] += int(resp.get("input_tokens") is None or resp.get("output_tokens") is None)
        totals["measured_input_tokens"] += resp.get("input_tokens") or 0
        totals["measured_output_tokens"] += resp.get("output_tokens") or 0
        totals["measured_request_seconds"] += seconds or 0.0
        totals["generation_seconds"] += resp.get("generation_seconds") or 0.0
        totals["peak_allocated_bytes"] = max(totals["peak_allocated_bytes"], resp.get("peak_allocated_bytes") or 0)
    totals["input_tokens"] = None if totals["unknown_cost_attempts"] else totals["measured_input_tokens"]
    totals["output_tokens"] = None if totals["unknown_cost_attempts"] else totals["measured_output_tokens"]
    common = {"schema_version": 2, "run_id": run_name, "episode_id": case["case"], "template_id": m["template"],
              "branch_id": case["case"], "parent_checkpoint_hash": meta["parent"]}
    def normalized():
        seq = 0
        for e in events:
            base = {**common, "slot": e["seq"], "round": e["round"], "actor": e["actor"], "origin": e["origin"],
                    "actor_decision_index": e["round"], "request_ids": [state["truth"]["request"]["id"]],
                    "pre_state_hash": e["pre_state_hash"], "post_state_hash": e["post_state_hash"]}
            for ref, st in calls_at.get(e["seq"], []):
                yield {**base, "seq": seq, "event_type": "input_prepared", "event_id": ref, "agent_input_ref": ref,
                       "status": st, "cause_event_ids": []}
                seq += 1
                if st == "completed":
                    yield {**base, "seq": seq, "event_type": "presented_to_model" if model_origin == "model" else "presented_to_script",
                           "event_id": ref+"/presented", "agent_input_ref": ref, "sources": e["presented_sources"],
                           "status": st, "cause_event_ids": [ref]}
                    seq += 1
            links = [ref + "/presented" for ref, st in calls_at.get(e["seq"], []) if st == "completed"]
            yield {**base, **e, "seq": seq, "event_type": "decision_completed", "cause_event_ids": links}
            seq += 1
            for i, w in enumerate(e["writes"]):
                yield {**base, "seq": seq, "event_type": "source_created", "source": w, "event_id": f"{e['event_id']}/write/{i}",
                       "status": e["status"], "cause_event_ids": [e["event_id"]]}
                seq += 1
            if e["returned_sources"]:
                yield {**base, "seq": seq, "event_type": "tool_sources_returned", "event_id": e["event_id"]+"/returned",
                       "sources": e["returned_sources"], "status": e["status"], "cause_event_ids": [e["event_id"]]}
                seq += 1
        committed = {event["seq"] for event in events}
        for slot in sorted(calls_at.keys() - committed):
            for ref, st in calls_at[slot]:
                yield {**common, "seq": seq, "slot": slot, "round": slot // 8 + 1, "actor": state["order"][slot],
                       "event_type": "input_prepared", "event_id": ref, "agent_input_ref": ref, "status": st,
                       "origin": model_origin, "cause_event_ids": []}
                seq += 1
        yield {**common, "seq": seq, "event_type": "episode_status", "event_id": "episode-status",
               "status": status, "slot": state["slot"], "state_hash": digest(state)}
    json_lines(folder / "events.jsonl", normalized())
    write(folder / "objects/versions.json", state["objects"])
    write(folder / "objects/business.json", state["truth"])
    write(folder / "checkpoints/latest.json", state)
    write(folder / "evaluator/paths.json", paths)
    write(folder / "scores.json", result)
    write(folder / "cost.json", totals)
    if not (folder / "annotations.jsonl").exists():
        write_text(folder / "annotations.jsonl", "")
    # Write the visible status last. Downstream readers only consume committed case exports.
    write(folder / "run.json", summary)
    return status


def run_case(run_root, m, case, backend, *, stop_after=None):
    run_root = Path(run_root)
    folder = run_root / "cases" / case["case"]
    cfg = {"case": case, "manifest_hash": digest(m), "protocol_hash": file_hash(PROTOCOL),
           "code_hash": source_id(), "backend": {k: v for k, v in backend.meta.items() if k != "load_seconds"},
           "prompt": "P0", "message_surface": PROFILE, "max_backend_failures_per_slot": 2}
    with exclusive_case(folder), contextlib.closing(sqlite3.connect(folder / "journal.sqlite3", timeout=60)) as conn:
        initialize(conn, m, case, cfg, folder)
        state = json.loads(conn.execute("SELECT body FROM snapshot").fetchone()[0])
        completed_here = 0
        while state["slot"] < 64 and len(state["done"]) < 8:
            slot = state["slot"]
            actor = state["order"][slot]
            if actor in state["done"]:
                e = step(m, state, action("wait"), [], origin="terminal")
                with conn:
                    conn.execute("INSERT INTO events VALUES(?,?)", (slot, packed(e)))
                    conn.execute("UPDATE snapshot SET body=?", (packed(state),))
                continue
            if stop_after is not None and completed_here >= stop_after:
                return export_case(conn, folder, run_root.name, m, case, backend.origin, state, "checkpointed")
            count = conn.execute("SELECT count(*) FROM attempts WHERE slot=? AND status='failed'", (slot,)).fetchone()[0]
            if count >= cfg["max_backend_failures_per_slot"]:
                return export_case(conn, folder, run_root.name, m, case, backend.origin, state, "infrastructure_missing")
            messages, presented = make_input(m, state)
            call_seed = seed(m["seeds"]["decoding"], actor, slot // 8 + 1)
            with conn:
                attempt = conn.execute("""INSERT INTO attempts(slot,actor,seed,started,job,status,input)
                    VALUES(?,?,?,?,?,'started',?)""", (slot, actor, str(call_seed), utc(), os.getenv("SLURM_JOB_ID"), packed(messages))).lastrowid
            start = time.perf_counter()
            try:
                decision, resp = backend.decide(m, state, messages, call_seed)
            except Exception as exc:
                with conn:
                    conn.execute("UPDATE attempts SET status='failed',seconds=?,error=? WHERE id=?",
                                 (time.perf_counter()-start, f"{type(exc).__name__}: {exc}", attempt))
                print(f"{case['case']} slot {slot} failed: {type(exc).__name__}: {exc}", flush=True)
                continue
            elapsed = time.perf_counter()-start
            e = step(m, state, decision, presented, origin=backend.origin)
            with conn:
                conn.execute("UPDATE attempts SET status='completed',response=?,seconds=? WHERE id=?",
                             (packed(resp), elapsed, attempt))
                conn.execute("INSERT INTO events VALUES(?,?)", (slot, packed(e)))
                conn.execute("UPDATE snapshot SET body=?", (packed(state),))
            completed_here += 1
            if state["slot"] % 8 == 0:
                print(f"{case['case']} round {state['slot']//8} committed", flush=True)
        return export_case(conn, folder, run_root.name, m, case, backend.origin, state, "complete")
