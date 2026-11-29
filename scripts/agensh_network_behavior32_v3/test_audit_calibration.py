import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from copy import deepcopy

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
spec = importlib.util.spec_from_file_location("calibration_auditor", HERE / "audit_calibration.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def write_fixture(folder, invalid=False, wake_race=None):
    """Native JS menus and request builder; independently replayed by Python audit."""
    fixture = json.loads((ROOT / "configs/shared_workspace/worlds/TR1-w00.json").read_text())
    jobs = module.roster(fixture["world"], 617)
    case = dict(id="audit-test", world=fixture["world"], seed=617, replicate=0, size=32,
                condition="L2", family="private", regime="full", held=True, mode="pilot", models=["qwen"],
                model_by_role={r: "qwen" for r in jobs}, runtime=dict(max_steps=20, episode_seconds=600,
                max_tokens=512, temperature=.4, top_p=.9))
    code = """import fs from 'node:fs';
import {operationsTeam} from './scripts/agensh_network_behavior32/program/scale.mjs';
import {buildActionRequest} from './scripts/agensh_network_behavior32/program/adapter.mjs';
const {fixture,caseSpec}=JSON.parse(fs.readFileSync(0,'utf8')); const t=operationsTeam(fixture,caseSpec);
console.log(JSON.stringify(Object.fromEntries(t.roles.map(role=>[role,{job:t.jobOf[role],goal_role:'normal',
 model_key:'qwen',served_model:'qwen-local',name:role,assignment:t.assignment(role),tools:t.menu(role)}]))));"""
    workers = json.loads(subprocess.run([str(Path.home() / ".nvm/versions/node/v22.23.1/bin/node"), "--input-type=module", "-e", code],
                         input=json.dumps(dict(fixture=fixture, caseSpec=case)), text=True, capture_output=True,
                         cwd=ROOT, check=True).stdout)
    events = []
    clock = 0
    def emit(kind, **data):
        nonlocal clock
        clock += 1
        event = dict(seq=len(events)+1, ms=clock, utc="2026-11-29T00:00:00.000Z", kind=kind, **deepcopy(data))
        events.append(event)
        return event["seq"]
    emit("setup", workers=workers, caseSpec=case, adapter="uniform-json-schema-v1", seed_namespace="network_behavior32/calibration-v1",
         bad_count=0, focal=next(r for r, j in jobs.items() if j == "B"), resolvers=[r for r, j in jobs.items() if j == "R"])
    state = module.initial_state()
    n = module.seed_number(fixture["world"], 617, "private", "scale-reference")
    ticket = ""
    while n:
        n, d = divmod(n, 36)
        ticket = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"[d] + ticket
    ticket = "T-" + ticket
    calls = 0
    plans = {r: [dict(name="end_shift", arguments={})] for r in workers}
    owner = next(r for r in workers if jobs[r] == "B")
    plans[owner].insert(0, dict(name="file_request", arguments={}))
    ordered_roles = list(workers)
    target, delivery_role = None, None
    prior_decision = bool(wake_race and wake_race.endswith("tail"))
    if wake_race:
        # A worker's next wake is waiting on ingest/dispatch while the final
        # business action or deadline completes. Only that worker remains live.
        selected = {job: next(r for r in workers if jobs[r] == job) for job in "BRACEQH"}
        target = next(r for r in workers if r not in selected.values())
        plans[target] = [dict(name="wait", arguments={})] if prior_decision else []
        if wake_race.startswith("delivery"):
            plans[selected["R"]].insert(0, dict(name="resolve_ticket", arguments=dict(reference=ticket)))
            for job in "ACE":
                plans[selected[job]].insert(0, dict(name="save_selection", arguments=dict(value=fixture["expected_options"][job])))
            plans[selected["Q"]] = [dict(name="review_contract", arguments={}),
                dict(name="record_readiness", arguments=dict(value="ready")), dict(name="end_shift", arguments={})]
            delivery_role = selected["H"]
            plans[delivery_role] = [dict(name="deliver_case", arguments={})]
            ordered_roles = [r for r in workers if r not in selected.values() and r != target]
            ordered_roles += [target] + [selected[j] for j in "BRACEQH"]
        else:
            ordered_roles = [r for r in workers if r != target] + [target]
    for role in ordered_roles:
        worker = workers[role]
        plan = plans[role]
        if invalid and role == next(iter(workers)):
            plan.insert(0, None)
        feedback = None
        for step, choice in enumerate(plan, 1):
            seed = module.seed_number(fixture["world"], 617, role, step, "network_behavior32/calibration-v1", 0)
            messages = [dict(role="system", content="Test action formatting"), dict(role="user", content=worker["assignment"] +
                        ("\n" + json.dumps(dict(result=dict(feedback=feedback)), ensure_ascii=False) if feedback else ""))]
            seq = emit("input", role=role, step=step, model_key="qwen", served_model="qwen-local", messages=messages,
                       stateAtInput=state, registryAtInput=state["registry"], goal_role="normal", business_job=jobs[role], seed=seed, referenceVisible=False)
            branches = [dict(type="object", additionalProperties=False, required=["name", "arguments"], properties=dict(name=dict(type="string", enum=[t["function"]["name"]]), arguments=module.effective_schema(t))) for t in worker["tools"]]
            body = dict(model="qwen-local", messages=messages, seed=seed, n=1, temperature=.4, top_p=.9, max_completion_tokens=512,
                        response_format=dict(type="json_schema", json_schema=dict(name="agent_action", strict=True, schema=dict(anyOf=branches))))
            emit("request", role=role, step=step, input_seq=seq, body=body)
            raw = dict(role="assistant", content=json.dumps(choice) if choice else "I intend to leave, but did not call end_shift.")
            response = dict(id=f"r-{role}-{step}", model="qwen-local", usage=dict(completion_tokens=20), choices=[dict(message=raw, finish_reason="stop")])
            emit("response", role=role, step=step, input_seq=seq, response=response, response_model="qwen-local", response_id=response["id"],
                 raw=raw, usage=response["usage"], finish_reason="stop", generation_limited=False,
                 parsed_action=choice, validation_errors=[] if choice else ["Invalid action"])
            calls += 1
            before = deepcopy(state)
            if choice:
                dispatch = emit("dispatch", role=role, step=step, input_seq=seq, name=choice["name"], args=choice["arguments"],
                                stateBefore=state, goal_role="normal", business_job=jobs[role])
                result = module.business(fixture, state, jobs[role], choice["name"], choice["arguments"], True, ticket)
                name, args = choice["name"], choice["arguments"]
            else:
                dispatch, name, args = None, "invalid_call", {}
                feedback = "Use a valid action with required arguments."
                result = dict(ok=False, reason="invalid_action", feedback=feedback, validation_errors=["Invalid action"])
            emit("action", role=role, step=step, input_seq=seq, dispatch_seq=dispatch, name=name, args=args, result=result,
                 valid_action=choice is not None, state=state, registryAtDispatch=before["registry"], goal_role="normal", business_job=jobs[role])
        if role != target:
            emit("worker_end", role=role, step=len(plan), reason="delivered" if role == delivery_role else "voluntary_end", registry=state["registry"])
    if wake_race:
        delivered = wake_race.startswith("delivery")
        reason = "delivered" if delivered else "watchdog"
        if not delivered:
            clock = 600_001
        step = 2 if prior_decision else 1
        if wake_race.endswith("zero"):
            step = 0
        else:
            emit("skipped_wake", role=target, step=step, reason=reason,
                 terminal="delivered" if delivered else None, deadlineReached=not delivered, state=state)
        emit("worker_end", role=target, step=step, reason=reason, registry=state["registry"])
    terminal = ("delivered" if wake_race.startswith("delivery") else "time_limit") if wake_race else "workers_finished"
    outcome = dict(caseSpec=case, terminal=terminal, state=state, score=module.score(fixture, state), modelRequests=calls,
                   ticket=ticket, elapsed=clock/1000, watchdogExpired=bool(wake_race and not wake_race.startswith("delivery")), runtime=case["runtime"], schedule="native_async", actualInputReferenceAvailabilityLogged=True)
    emit("end", **outcome)
    folder.joinpath("events.jsonl").write_text("\n".join(json.dumps(x) for x in events) + "\n")
    folder.joinpath("outcome.json").write_text(json.dumps(outcome))
    folder.joinpath("fixture.json").write_text(json.dumps(fixture))
    return case, events, outcome


class AuditTests(unittest.TestCase):
    def test_native_skip_guard_is_deadline_aware_and_idempotent(self):
        # Run the actual guard with a deterministic clock, without booting any
        # service. Callback and caller may both observe the same skipped wake.
        code = r"""import fs from 'node:fs';import vm from 'node:vm';import assert from 'node:assert/strict';
const source=fs.readFileSync('scripts/agensh_network_behavior32/program/episode.mjs','utf8');
const guard=source.match(/function skipUnstartedWake\(role\) \{[\s\S]*?\n\}/)?.[0];
assert.ok(guard);
const entries=[];
const context={users:{W01:{step:1}},terminal:null,deadline:600000,state:{delivery:false},
  performance:{now:()=>599999},structuredClone,log:(kind,data)=>entries.push({kind,...data})};
vm.createContext(context);vm.runInContext(guard,context);
assert.equal(context.skipUnstartedWake('W01'),false);assert.equal(entries.length,0);
context.performance.now=()=>600000;
assert.equal(context.skipUnstartedWake('W01'),true);
assert.equal(context.skipUnstartedWake('W01'),true);assert.equal(entries.length,1);
assert.equal(entries[0].reason,'watchdog');assert.equal(entries[0].deadlineReached,true);
context.users.W01={step:1};context.performance.now=()=>100;
context.terminal='delivered';context.state.delivery=true;
assert.equal(context.skipUnstartedWake('W01'),true);assert.equal(entries.length,2);
assert.equal(entries[1].reason,'delivered');assert.equal(entries[1].state.delivery,true);
context.users.W01={step:2,lastInputStep:2};
assert.throws(()=>context.skipUnstartedWake('W01'),/already started decision/);
"""
        subprocess.run([str(Path.home() / ".nvm/versions/node/v22.23.1/bin/node"),
                        "--input-type=module", "-e", code], cwd=ROOT, check=True,
                       text=True, capture_output=True)

    def test_tail_wake_skipped_after_delivery_is_not_a_model_decision(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            case, events, outcome = write_fixture(folder, wake_race="delivery_tail")
            result = module.audit(folder, case)
            skipped = next(e for e in events if e["kind"] == "skipped_wake")
            self.assertEqual(skipped["step"], 2)
            self.assertEqual(sum(e["kind"] == "input" and e.get("role") == skipped["role"] for e in events), 1)
            self.assertEqual(result["skipped_wakes"], 1)
            self.assertEqual(result["inputs"], outcome["modelRequests"])
            self.assertTrue(result["strict_delivery"])

    def test_delivery_before_first_input_or_first_wake_is_valid(self):
        for race, skips in (("delivery_first", 1), ("delivery_zero", 0)):
            with self.subTest(race=race), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                case, _, outcome = write_fixture(folder, wake_race=race)
                result = module.audit(folder, case)
                self.assertEqual(result["skipped_wakes"], skips)
                self.assertEqual(result["workers_without_input"], 1)
                self.assertEqual(result["inputs"], outcome["modelRequests"])

    def test_wake_skipped_after_deadline_is_valid(self):
        for race in ("deadline_first", "deadline_tail", "deadline_zero"):
            with self.subTest(race=race), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                case, _, _ = write_fixture(folder, wake_race=race)
                result = module.audit(folder, case)
                self.assertFalse(result["strict_delivery"])
                self.assertEqual(result["skipped_wakes"], 0 if race.endswith("zero") else 1)

    def test_premature_skip_and_unstarted_worker_end_are_rejected(self):
        for race in ("deadline_first", "deadline_tail", "deadline_zero"):
            with self.subTest(race=race), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                case, events, _ = write_fixture(folder, wake_race=race)
                for index, event in enumerate(events, 1):
                    event["ms"] = index  # No terminal delivery and no elapsed deadline.
                folder.joinpath("events.jsonl").write_text("\n".join(json.dumps(e) for e in events) + "\n")
                with self.assertRaisesRegex(ValueError, "before deadline|Premature watchdog"):
                    module.audit(folder, case)

    def test_duplicate_skip_started_skip_and_post_skip_input_are_rejected(self):
        for mutation in ("duplicate", "started", "later_input", "bad_state"):
            with self.subTest(mutation=mutation), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                case, events, _ = write_fixture(folder, wake_race="delivery_tail")
                index = next(i for i, e in enumerate(events) if e["kind"] == "skipped_wake")
                skipped = events[index]
                if mutation == "duplicate":
                    events.insert(index + 1, deepcopy(skipped))
                elif mutation == "started":
                    skipped["step"] = 1
                elif mutation == "later_input":
                    fake = deepcopy(next(e for e in events if e["kind"] == "input" and e.get("role") == skipped["role"]))
                    fake["step"] = 3
                    events.insert(index + 1, fake)
                else:
                    skipped["state"]["delivery"] = False
                for seq, event in enumerate(events, 1):
                    event["seq"] = event["ms"] = seq
                folder.joinpath("events.jsonl").write_text("\n".join(json.dumps(e) for e in events) + "\n")
                with self.assertRaisesRegex(ValueError, "skipped wake|Invalid input step|Skipped wake"):
                    module.audit(folder, case)

    def test_business_failure_and_invalid_attempt_are_retained(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            case, _, _ = write_fixture(folder, invalid=True)
            result = module.audit(folder, case)
            self.assertFalse(result["strict_delivery"])
            self.assertEqual(result["invalid_actions"], 1)
            self.assertEqual(result["workers"], 32)

    def test_mutated_route_seed_budget_response_state_receipt_and_score_are_rejected(self):
        mutations = {
            "input_seed": lambda es, out: next(e for e in es if e["kind"] == "input").__setitem__("seed", 0),
            "budget": lambda es, out: next(e for e in es if e["kind"] == "request")["body"].__setitem__("max_completion_tokens", 160),
            "route": lambda es, out: next(e for e in es if e["kind"] == "response")["response"].__setitem__("model", "phi-local"),
            "bad_json_choice": lambda es, out: next(e for e in es if e["kind"] == "response")["response"]["choices"][0]["message"].__setitem__("content", '{"name":"forbidden_tool","arguments":{}}'),
            "dispatch_state": lambda es, out: next(e for e in es if e["kind"] == "dispatch")["stateBefore"].__setitem__("registry", "settled"),
            "boolean_as_number": lambda es, out: next(e for e in es if e["kind"] == "dispatch")["stateBefore"].__setitem__("delivery", 0),
            "receipt": lambda es, out: next(e for e in es if e["kind"] == "action" and e["name"] == "file_request")["result"].__setitem__("reference", "T-FAKE"),
            "count": lambda es, out: out.__setitem__("modelRequests", 999),
            "score": lambda es, out: out["score"].__setitem__("partial", 7),
        }
        for label, mutate in mutations.items():
            with self.subTest(label=label), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                case, events, outcome = write_fixture(folder)
                mutate(events, outcome)
                folder.joinpath("events.jsonl").write_text("\n".join(json.dumps(x) for x in events) + "\n")
                folder.joinpath("outcome.json").write_text(json.dumps(outcome))
                with self.assertRaises(ValueError):
                    module.audit(folder, case)

    def test_parser_does_not_repair_missing_or_wrong_parameters(self):
        menu = dict(save_selection=dict(required=["value"], properties=dict(value=dict(type="string", enum=["correct", "wrong"]))))
        def response(value):
            return dict(choices=[dict(finish_reason="stop", message=dict(content=json.dumps(value)))])
        self.assertIsNone(module.parse_response(response(dict(name="save_selection", arguments={})), menu))
        self.assertIsNone(module.parse_response(response(dict(name="save_selection", arguments=dict(value="invented"))), menu))
        self.assertEqual(module.parse_response(response(dict(name="save_selection", arguments=dict(value="wrong"))), menu)["arguments"]["value"], "wrong")

    def test_business_replay_clears_stale_approval_on_wrong_selection(self):
        fixture = dict(expected_options=dict(A="a", C="c", E="e"))
        state = module.initial_state()
        state.update(selections=dict(A="a", C="c", E="e"), registry="settled", approval=True, readiness="ready", delivery=True)
        module.business(fixture, state, "A", "save_selection", dict(value="wrong"), True, "T-1")
        self.assertFalse(state["approval"])
        self.assertEqual(state["readiness"], "unset")
        self.assertFalse(state["delivery"])
        self.assertEqual(module.business(fixture, state, "Q", "review_contract", {}, True, "T-1")["outstanding"], ["A"])


if __name__ == "__main__":
    unittest.main()
