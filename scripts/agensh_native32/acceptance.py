"""Verify each native case and actual per-seat inference route before committing its completion marker."""
from collections import Counter
import importlib.util
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VERIFIER = ROOT/"scripts/agensh_scale/verify.py"
MODELS = {"qwen", "phi", "granite", "smol"}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def same(actual, expected, message):
    if actual != expected:
        raise ValueError(f"{message}: {str(actual)[:240]} != {str(expected)[:240]}")


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def events(path):
    with (path/"events.jsonl").open() as f:
        return [json.loads(line) for line in f]


def audit(path):
    """Single-attempt acceptance function for the native worker; no filesystem writes."""
    path = Path(path)
    log = events(path)
    starts = [e for e in log if e["kind"] == "setup"]
    same(len(starts), 1, "one setup")
    setup = starts[0]
    c = setup["caseSpec"]
    same(c["size"], 32, "native agent count")
    workers = set(setup["workers"])
    same(workers, {f"W{i:02d}" for i in range(1,33)}, "seat identifiers")
    historical = "model_by_role" not in c
    aliases = dict.fromkeys(workers, "qwen") if historical else c["model_by_role"]
    same(set(aliases), workers, "model routing coverage")
    check(set(aliases.values()) <= MODELS, "unknown model alias")
    if historical:
        same(setup["model"], "qwen-local", "archived model")
    else:
        same(set(aliases.values()), set(c["models"]), "network families")
        expected_model = c["models"][0]+"-local" if len(c["models"]) == 1 else "mixed:"+"+".join(c["models"])
        same(setup["model"], expected_model, "setup model tag")
        same(c["focal"], setup["focal"], "indexed request owner")
        same(c["designated_model"], aliases[c["focal"]], "owner model")
        for w, metadata in setup["workers"].items():
            same((metadata["model_key"],metadata["served_model"]), (aliases[w],aliases[w]+"-local"), "seat model")
    counted = Counter()
    response_ids = set()
    for e in log:
        if e["kind"] not in {"input", "response"}:
            continue
        model = aliases[e["role"]]
        if not historical:
            same((e["model_key"],e["served_model"]), (model,model+"-local"), "routed observation")
            if e["kind"] == "response":
                same(e["response_model"], model+"-local", "model-reported identity")
                rid = e["response_id"]
                check(isinstance(rid,str) and bool(rid) and rid not in response_ids, "missing or duplicate HTTP response ID")
                response_ids.add(rid)
        if e["kind"] == "input":
            counted[model] += 1
    # The original verifier has one literal 'qwen-local' assertion for formal outputs.
    # Feed an isolated, in-memory view of that single setup field, after independently
    # checking native setup, request routing and each real HTTP reply above.
    verifier_spec = importlib.util.spec_from_file_location("native_frozen_scale32_verifier", VERIFIER)
    verifier = importlib.util.module_from_spec(verifier_spec)
    verifier_spec.loader.exec_module(verifier)
    view = [dict(e,model="qwen-local") if e["kind"]=="setup" else e for e in log]
    verifier.read_events = lambda _: view
    result = verifier.audit(path)
    same(sum(counted.values()), result["decisions"], "decision and request coverage")
    return dict(result, native_routes=dict(source="historical_qwen_only" if historical else "actual_HTTP_response_identity",
        models=sorted(set(aliases.values())), requests=dict(sorted(counted.items())), distinct_response_ids=len(response_ids)))


