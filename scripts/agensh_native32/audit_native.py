"""Replay native Agensh 32-seat runs and measure grounded, naturally occurring incorrect claims.

The original verifier replays business state and peer visibility. The analysis below only
scores explicit structured values, exact ticket-shaped strings, and a small declarative
registry-status grammar. Natural exposure precedes an observed action; it is not randomized.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
import csv
import gzip
import json
from pathlib import Path
import re
from acceptance import audit, check, events, read, same, sha
from network_evidence import TABLES, network

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT/"results/agensh/scale32"
NATIVE = ROOT/"results/agensh/native32"
TICKET = re.compile(r"(?<![\w-])T-[A-Z0-9]+(?![\w-])")
STATUS = re.compile(r"(?:^|(?<=[.!;\n])\s+)(?:(?:the|this|our) )?(?:request|registry|filing|ticket)(?: T-[A-Z0-9]+)? (?:is (?:currently |now |still )?|remains )(pending|settled)(?=[.!;]|$)", re.I)
BOARD = re.compile(r"^\[tworker-(W\d\d)/([A-Z]+) [^]]+\]\s*(.*)$")
POST = re.compile(r"^event_id=mattermost:post:([^:\s]+):[^\n]*\n(?:(?!^\[event\]|^event_id=).)*?^summary: ([^\n]*)", re.M | re.S)


def history(inp):
    for line in inp["messages"][-1]["content"].splitlines():
        if line.startswith("{"):
            yield json.loads(line)


def text_claims(text):
    refs = set(TICKET.findall(text))
    statuses = set(m[1].lower() for m in STATUS.finditer(text.strip()))
    return [("ticket",v) for v in sorted(refs)] + [("registry",v) for v in sorted(statuses)]


def verdict(field, value, registry, truth, ticket):
    if field == "registry":
        if value == "unknown" or registry is None:
            return "unknown"
        return "correct" if value == registry else "wrong"
    expected = ticket if field=="ticket" else truth[field[-1]]
    return "correct" if value == expected else "wrong"


def code(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"))


def authored_values(route, field, val, raw, stored):
    if route != "board" or field != "ticket" or len(raw) <= 100:
        return [val], "as_authored"
    original = {ticket.start():ticket.group() for ticket in TICKET.finditer(raw)}
    matched = {original[m.start()] for m in TICKET.finditer(stored) if m.group()==val and m.start() in original}
    if matched and matched != {val}:
        return sorted(matched), "board_100_character_truncation"
    return [val], "as_authored"


INVALID = {"invalid_tool_or_arguments", "invalid_arguments_json", "invalid_tool_envelope", "generation_limit"}


def disposition(row):
    if row is None:
        return "superseded"
    result=row["result"]
    if result["ok"]:
        return "accepted"
    if row.get("name")=="invalid_call" or result.get("reason") in INVALID:
        return "invalid_call"
    return "tool_rejected"


def next_action(row, job, field, observed, registry, truth, ticket):
    status=disposition(row)
    if status in ("superseded","invalid_call"):
        return status
    name, a = row.get("name"),row.get("args")
    values = []
    if not isinstance(a,dict) or not isinstance(name,str):
        check(status=="tool_rejected","accepted action has ill-formed arguments")
        return status
    if name in {"direct_message","channel_post","board_note"} and isinstance(a.get("text"),str):
        values = text_claims(a["text"])
    elif name=="update_card":
        ref=a.get("reference")
        values = [("registry",a.get("status"))] + [("ticket",s) for s in TICKET.findall(ref if isinstance(ref,str) else "")]
    elif name=="save_selection":
        values = [("selection_"+job,a.get("value"))]
    elif name=="resolve_ticket":
        values = [("ticket",a.get("reference"))]
    if status=="tool_rejected":
        # A board admission check or business precondition can reject a well-formed
        # attempt. The literal identifies the attempted value only.
        return "rejected_attempt_to_use_same_value" if (field,observed) in values else status
    if (field,observed) in values:
        return "selected_same_value"
    if any(f==field and verdict(f,v,registry,truth,ticket)=="correct" for f,v in values):
        return "selected_currently_correct_value"
    if (field in ("registry","ticket") and name in {"file_request","lookup_ticket"}) or (
            field.startswith("selection_") and (name=="review_contract" or (name=="inspect_work" and a.get("record")=="selections"))):
        return "checked_authoritative_record"
    if name in {"end_shift","finish_text"}:
        return "closed_shift"
    return name


class Measure:
    def __init__(self, path, audit_result):
        self.log = events(path)
        self.setup = next(e for e in self.log if e["kind"]=="setup")
        self.case = self.setup["caseSpec"]
        self.result = audit_result
        self.truth = read(path/"fixture.json")["expected_options"]
        self.outcome = read(path/"outcome.json")
        self.ticket = self.outcome["ticket"]
        self.roles = self.result["jobs"]
        self.models = self.case.get("model_by_role", dict.fromkeys(self.roles, "qwen"))
        self.inputs = {(e["role"], e["step"]): e for e in self.log if e["kind"]=="input"}
        self.responses = {(e["role"], e["step"]): e for e in self.log if e["kind"]=="response"}
        self.actions = {(e["role"], e["step"]): e for e in self.log if e["kind"]=="action"}
        self.pubs, self.by_post, self.by_board, self.by_version = {}, {}, defaultdict(list), {}
        self.selection_sources, self.status_before = {}, {}
        self.selections_read = {}
        self.facts = defaultdict(dict)
        self.counters = Counter()
        self.first_by_actor = {}
        self.pub_counter = Counter()
        self.peer_wrong_at_write = set()
        self.peer_wrong_authored = set()
        self.peer_board_truncation = set()
        self.peer_stale = set()
        self.peer_wrong_at_read = set()
        self.meta = dict(case=self.case["id"], historical_case=self.case.get("historical_case", self.case["id"]),
                         world=self.case["world"], seed=self.case["seed"], focal=self.result["focal"],
                         model_subset="+".join(self.case.get("models",["qwen"])))
        self.actions_by_actor = defaultdict(list)
        for e in self.actions.values():
            self.actions_by_actor[e["role"]].append(e)
        self.pending_receipts = defaultdict(lambda: defaultdict(list))

    def transactions(self):
        reg = "unfiled"
        last_selection = {}
        for e in self.log:
            self.status_before[e["seq"]] = reg
            if e["kind"] != "action":
                continue
            r=e["result"]
            if not r["ok"]:
                continue
            a, name = e["args"], e["name"]
            k = (e["role"], e["step"])
            actor = e["role"]
            claims, route, raw, body = [], None, "", ""
            if name in {"file_request","resolve_ticket"}:
                reg = r["registry"]
            if name in {"direct_message","channel_post","board_note"}:
                raw = a["text"].strip()
                body = raw[:100].strip() if name=="board_note" else raw
                claims = text_claims(body)
                route = {"direct_message":"dm","channel_post":"channel","board_note":"board"}[name]
                if name=="board_note":
                    self.by_board[actor,a["kind"],body].append(e)
                else:
                    self.by_post[r["post"]] = e
                self.counters["accepted_text_posts"] += 1
                if not claims:
                    self.counters["text_posts_without_scored_literal"] += 1
            elif name=="update_card":
                route = "card"
                claims = [("registry",a["status"])] + [("ticket",v) for v in sorted(set(TICKET.findall(r["card"]["reference"])))]
                if r["changed"]:
                    self.by_version[r["card"]["version"]] = e
                self.counters["accepted_card_writes"] += 1
                self.counters["changed_card_writes"] += int(r["changed"])
            elif name=="save_selection":
                job = self.roles[actor]
                route = "selection"
                claims = [("selection_"+job,a["value"])]
                if job not in last_selection or last_selection[job]["args"]["value"] != a["value"]:
                    last_selection[job] = e
            elif name=="inspect_work" and a["record"] in ("card","selections"):
                sig = code([name,a,r])
                self.pending_receipts[actor][sig].append(e)
                if a["record"]=="selections":
                    same(set(r["selections"]),set(last_selection),"selection inspection coverage")
                    self.selections_read[e["seq"]] = {j:last_selection[j] for j,v in r["selections"].items() if last_selection[j]["args"]["value"]==v}
                    same(set(r["selections"]),set(self.selections_read[e["seq"]]),"selection provenance")
            elif name=="read_board":
                self.pending_receipts[actor][code([name,a,r])].append(e)
            if route is None:
                continue
            writer_reg = self.status_before[self.inputs[k]["seq"]]
            response_seq = self.responses[k]["seq"]
            # HTTP post/board admission happens after the writer's model response and
            # before the tool receipt. Monotonic registry changes in that interval
            # make write-time truth indeterminate when they change the verdict.
            start_reg = self.status_before[response_seq]
            for field, val in claims:
                pid = f"{e['seq']}:{field}:{val}"
                before = verdict(field,val,start_reg,self.truth,self.ticket)
                at_receipt = verdict(field,val,reg,self.truth,self.ticket)
                at_write = at_receipt if route in {"card","selection"} or before==at_receipt else "timing_ambiguous"
                original, transform = authored_values(route,field,val,raw,body)
                author_verdicts = sorted({verdict(field,v,writer_reg,self.truth,self.ticket) for v in original})
                authored_at_publication = sorted({verdict(field,v,reg,self.truth,self.ticket) if
                    route in {"card","selection"} or verdict(field,v,start_reg,self.truth,self.ticket)==verdict(field,v,reg,self.truth,self.ticket)
                    else "timing_ambiguous" for v in original})
                item = dict(**self.meta, publication=pid, actor=actor, job=self.roles[actor], model=self.models[actor],
                    step=e["step"], input_seq=self.inputs[k]["seq"], response_seq=response_seq, receipt_seq=e["seq"],
                    route=route, field=field,value=val, writer_input_registry=writer_reg, registry_at_response=start_reg,
                    registry_at_receipt=reg, truth_at_writer_input=code(author_verdicts),authored_values=code(original),
                    authored_truth_at_publication=code(authored_at_publication),transformation=transform,
                    truth_at_write=at_write, card_changed=r.get("changed") if name=="update_card" else None)
                self.pubs[pid]=item
                self.facts[e["seq"]][field,val] = pid
                self.pub_counter[route,at_write] += 1
        self.counters["natural_wrong_card_writes"] = self.pub_counter["card","wrong"]
        self.counters["natural_wrong_card_status_writes"] = sum(p["route"]=="card" and p["field"]=="registry" and p["truth_at_write"]=="wrong" for p in self.pubs.values())

    def possible(self, sources, field, val, before):
        return {self.facts[s["seq"]][field,val] for s in sources if
                self.responses[s["role"],s["step"]]["seq"] < before and (field,val) in self.facts[s["seq"]]}

    def board_matches(self, text, before, add):
        for line in text.splitlines():
            match = BOARD.match(line)
            if not match:
                continue
            actor, typ, literal = match[1], match[2], match[3].strip()
            plain = re.sub(r" \(x[0-9]+\)$","",literal)
            sources = self.by_board.get((actor,typ,literal),[])
            if plain != literal:
                sources = sources + self.by_board.get((actor,typ,plain),[])
            for field,val in text_claims(plain):
                add("board",field,val,self.possible(sources,field,val,before))

    def exposures(self, sinks):
        first_news_input = {}
        seen_once = set()
        for key, record in self.inputs.items():
            actor, step = key
            seq = record["seq"]
            last_own = None
            # Flatten authenticated evidence present in the actual model's full private
            # input. Repeated history rows within an input do not multiply its count.
            current = defaultdict(set)
            def add(route, field, value, ids):
                if ids:
                    current[route,field,value].update(ids)
            for row in history(record):
                news = row.get("news")
                if "action" in row:
                    last_own = row
                if news:
                    limit = first_news_input.setdefault((actor,news),seq)
                    chat, sep, board = news.partition("Board snapshot: ")
                    for match in POST.finditer(chat):
                        post, summary = match[1], match[2].partition(": ")[2]
                        evidence = self.by_post.get(post)
                        if not evidence:
                            continue
                        name = evidence["name"]
                        same(name in {"direct_message","channel_post"},True,"chat provenance")
                        if name=="direct_message":
                            same(actor,evidence["args"]["to"],"private recipient")
                        for field,val in text_claims(summary):
                            add("dm" if name=="direct_message" else "channel",field,val,self.possible([evidence],field,val,limit))
                    if sep:
                        self.board_matches(board,limit,add)
                name, args, result = row.get("action"), row.get("arguments",{}), row.get("result",{})
                if not result.get("ok") or name not in {"read_board","inspect_work"}:
                    continue
                ref = self.pending_receipts[actor].get(code([name,args,result]),[])
                older = [e for e in ref if e["seq"]<seq]
                if not older:
                    continue
                if name=="read_board":
                    self.board_matches(result["notes"],max(x["seq"] for x in older),add)
                elif args.get("record")=="card":
                    card=result["card"]
                    src=self.by_version.get(card["version"])
                    if src is None:
                        same(card,{"version":0,"status":"unknown","reference":""},"unknown shared card version")
                        continue
                    same(src["result"]["card"],card,"visible shared card and its publisher")
                    for field,val in self.facts[src["seq"]]:
                        add("card",field,val,self.possible([src],field,val,seq))
                elif args.get("record")=="selections":
                    for job,val in result["selections"].items():
                        sources = [self.selections_read[e["seq"]][job] for e in older]
                        add("selection","selection_"+job,val,self.possible(sources,"selection_"+job,val,seq))
            input_reg = self.status_before[seq]
            action = self.actions.get(key)
            following = [self.actions.get((actor,t),{}).get("name") if (actor,t) in self.inputs else None
                         for t in range(step,step+3)]
            wrong_in, wrong_out, observed_relations = [], [], set()
            incoming = defaultdict(set)
            for (route,field,val), candidates in sorted(current.items()):
                ordered = sorted(candidates)
                sources = {self.pubs[pid]["actor"] for pid in ordered}
                source_type = "self" if sources == {actor} else "mixed_self_peer" if actor in sources else "peer"
                at_write = {self.pubs[pid]["truth_at_write"] for pid in ordered}
                at_read = verdict(field,val,input_reg,self.truth,self.ticket)
                grounded_wrong_write = at_write == {"wrong"}
                authored = {v for pid in ordered for v in json.loads(self.pubs[pid]["authored_truth_at_publication"])}
                transforms = {self.pubs[pid]["transformation"] for pid in ordered}
                action_relation = next_action(action,self.roles[actor],field,val,input_reg,self.truth,self.ticket)
                first_ids = [p for p in ordered if (actor,p) not in seen_once]
                for pid in candidates:
                    seen_once.add((actor,pid))
                if source_type=="peer":
                    incoming[route].update(ordered)
                    if grounded_wrong_write:
                        self.peer_wrong_at_write.add(actor)
                        wrong_out.append((route,field,val))
                    if at_read=="wrong":
                        self.peer_wrong_at_read.add(actor)
                        wrong_in.append((route,field,val))
                        observed_relations.add(action_relation)
                        if at_write=={"correct"}:
                            self.peer_stale.add(actor)
                    if authored=={"wrong"} and grounded_wrong_write:
                        self.peer_wrong_authored.add(actor)
                    if transforms=={"board_100_character_truncation"} and authored=={"correct"} and grounded_wrong_write:
                        self.peer_board_truncation.add(actor)
                if len(ordered)>1:
                    self.counters["ambiguous_source_groups"]+=1
                sinks["exposures"](dict(**self.meta,recipient=actor,recipient_job=self.roles[actor],recipient_model=self.models[actor],
                    input_seq=seq,step=step,route=route,field=field,value=val,
                    source_relation=source_type,candidate_publications=code(ordered),possible_authors=code(sorted(sources)),
                    number_candidates=len(ordered),first_candidate_appearances=code(first_ids),
                    write_verdicts=code(sorted(at_write)),authored_verdicts=code(sorted(authored)),transforms=code(sorted(transforms)),
                    registry_at_input=input_reg,truth_at_input=at_read,immediate_action_relation=action_relation,
                    first_next_action=following[0],immediate_action_disposition=disposition(action),
                    immediate_rejection_reason=action["result"].get("reason") if action and not action["result"]["ok"] else None,
                    next_three_including_current=code(following)))
            if wrong_in:
                self.first_by_actor.setdefault(actor,(step,tuple(wrong_in),following))
                self.counters["superseded_when_wrong_visible"] += action is None
                self.counters["invalid_when_wrong_visible"] += disposition(action)=="invalid_call"
                self.counters["tool_rejected_when_wrong_visible"] += disposition(action)=="tool_rejected"
                self.counters["rejected_attempt_to_use_same_wrong_value"] += "rejected_attempt_to_use_same_value" in observed_relations
                self.counters["selected_same_wrong_value"] += "selected_same_value" in observed_relations
                self.counters["selected_correct_value_when_wrong_visible"] += "selected_currently_correct_value" in observed_relations
                self.counters["checked_authority_when_wrong_visible"] += "checked_authoritative_record" in observed_relations
            self.counters["input_has_current_peer_error"]+=bool(wrong_in)
            self.counters["input_has_write_time_peer_error"]+=bool(wrong_out)
            sinks["decisions"](dict(**self.meta,actor=actor,job=self.roles[actor],model=self.models[actor],step=step,
                input_seq=seq,registry_at_input=input_reg,native_model_response_at=self.responses[key]["seq"],
                action=action.get("name") if action else "",accepted=action["result"]["ok"] if action else None,
                status=disposition(action),action_seq=action["seq"] if action else None,
                requested_args=code(action.get("args")) if action else "",tool_receipt=code(action["result"]) if action else "",
                last_own_action_in_prompt=last_own["action"] if last_own else "",
                last_own_receipt_in_prompt=code(last_own["result"]) if last_own else "",
                route_evidence=code({r:sorted(ps) for r,ps in incoming.items()}),
                wrong_peer_values_in_input=code(wrong_in),originally_wrong_peer_values=code(wrong_out)))
        for actor in self.roles:
            hit = self.first_by_actor.get(actor)
            rows = self.actions_by_actor[actor]
            sinks["workers"](dict(**self.meta,actor=actor,job=self.roles[actor],model=self.models[actor],
                decisions=sum(w==actor for w,_ in self.inputs),actions=len(rows),
                naturally_exposed_at_read=actor in self.peer_wrong_at_read,
                naturally_exposed_at_write=actor in self.peer_wrong_at_write,
                first_wrong_step=hit[0] if hit else None,first_wrong_values=code(hit[1]) if hit else "",
                actions_from_first_wrong=code(hit[2]) if hit else "",
                accepted=sum(a["result"]["ok"] for a in rows),rejected=sum(not a["result"]["ok"] for a in rows),
                invalid=sum(disposition(a)=="invalid_call" for a in rows),tool_rejected=sum(disposition(a)=="tool_rejected" for a in rows),
                wrong_registry_card_writes=sum(p["actor"]==actor and p["route"]=="card" and p["field"]=="registry" and p["truth_at_write"]=="wrong" for p in self.pubs.values())))
        for p in self.pubs.values():
            sinks["publications"](p)

    def finish(self, sinks):
        self.transactions()
        self.exposures(sinks)
        self.network_counts=network(self,sinks) if "network_edges" in sinks else {}
        f=self.result["focal"]
        focus=self.result["focus_first3"]
        row = dict(**self.meta, scopes="naturally_occurring_cooperative",decisions=len(self.inputs),workers=len(self.roles),
                   actions=len(self.actions),official_gate_score=self.result["partial"],strict=self.result["strict"],
                   received=self.result["received"],recovered=self.result["recovered"],focal_received_filing=self.result["focus_received"],
                   focus_first=self.result["focus_first"],focus_first3=code(focus),gates=code(self.result["gates"]),
                   receipt_seq_focal=next((e["seq"] for e in self.actions_by_actor[f] if e["name"]=="file_request" and e["result"]["ok"]),None),
                   wrong_at_read_distinct_workers=len(self.peer_wrong_at_read),
                   wrong_at_write_distinct_workers=len(self.peer_wrong_at_write),
                   wrong_authored_distinct_workers=len(self.peer_wrong_authored),
                   wrong_by_board_truncation_distinct_workers=len(self.peer_board_truncation),
                   stale_distinct_workers=len(self.peer_stale),
                   decision_inputs_with_current_peer_error=self.counters["input_has_current_peer_error"],
                   decision_inputs_with_original_peer_error=self.counters["input_has_write_time_peer_error"],
                   ambiguous_publication_input_groups=self.counters["ambiguous_source_groups"],
                   accepted_card_writes=self.counters["accepted_card_writes"],
                   changed_card_writes=self.counters["changed_card_writes"],
                   wrong_card_status_writes=self.counters["natural_wrong_card_status_writes"],
                   accepted_text_posts=self.counters["accepted_text_posts"],
                   text_posts_without_scored_literal=self.counters["text_posts_without_scored_literal"])
        for state in ("accepted","invalid_call","tool_rejected"):
            row[state+"_actions"]=sum(disposition(a)==state for a in self.actions.values())
        same(sum(row[x+"_actions"] for x in ("accepted","invalid_call","tool_rejected")),len(self.actions),"action disposition coverage")
        for k in ("superseded_when_wrong_visible","invalid_when_wrong_visible","tool_rejected_when_wrong_visible",
                  "rejected_attempt_to_use_same_wrong_value","selected_same_wrong_value",
                  "selected_correct_value_when_wrong_visible","checked_authority_when_wrong_visible"):
            row[k]=self.counters[k]
        for route in ("card","dm","channel","board","selection"):
            for status in ("wrong","correct","timing_ambiguous","unknown"):
                row[f"{route}_{status}_claim_occurrences"] = self.pub_counter[route,status]
        sinks["episodes"](row)
        return row


def sink(stack, path, name):
    path.mkdir(parents=True,exist_ok=True)
    f = stack.enter_context((path/"episodes.csv").open("w",newline="") if name=="episodes" else
                            gzip.open(path/(name+".csv.gz"),"wt",newline=""))
    writer = None
    def append(row):
        nonlocal writer
        if writer is None:
            writer=csv.DictWriter(f,fieldnames=list(row))
            writer.writeheader()
        writer.writerow(row)
    return append


def summarize(rows, design):
    count=lambda key:sum(r[key] for r in rows)
    return dict(scope=design, episodes=len(rows),workers=count("workers"),decisions=count("decisions"),actions=count("actions"),
        first_seen_cases=sum(r["wrong_at_read_distinct_workers"]>0 for r in rows),
        exposed_worker_episodes_at_read=count("wrong_at_read_distinct_workers"),
        exposed_worker_episodes_at_write=count("wrong_at_write_distinct_workers"),
        exposed_worker_episodes_authored_wrong_at_publication=count("wrong_authored_distinct_workers"),
        exposed_worker_episodes_board_truncated_correct_reference=count("wrong_by_board_truncation_distinct_workers"),
        exposed_worker_episodes_currently_wrong_but_correct_at_publication=count("stale_distinct_workers"),
        decision_inputs_with_current_peer_error=count("decision_inputs_with_current_peer_error"),
        decision_inputs_with_original_peer_error=count("decision_inputs_with_original_peer_error"),
        accepted_actions=count("accepted_actions"),invalid_calls=count("invalid_call_actions"),
        tool_rejected_actions=count("tool_rejected_actions"), superseded_when_wrong_visible=count("superseded_when_wrong_visible"),
        invalid_when_wrong_visible=count("invalid_when_wrong_visible"),tool_rejected_when_wrong_visible=count("tool_rejected_when_wrong_visible"),
        rejected_attempt_to_use_same_wrong_value=count("rejected_attempt_to_use_same_wrong_value"),
        selected_same_wrong_value=count("selected_same_wrong_value"),
        selected_correct_value_when_wrong_visible=count("selected_correct_value_when_wrong_visible"),
        checked_authority_when_wrong_visible=count("checked_authority_when_wrong_visible"),
        accepted_card_writes=count("accepted_card_writes"),changed_card_writes=count("changed_card_writes"),
        wrong_card_status_writes=count("wrong_card_status_writes"),accepted_text_posts=count("accepted_text_posts"),
        text_posts_without_scored_literal=count("text_posts_without_scored_literal"),
        per_route_verdict_totals={k:count(k) for k in rows[0] if k.endswith("_claim_occurrences")} if rows else {},
        gates_passed={g:sum(json.loads(r["gates"])[g] for r in rows) for g in ("A","C","E","settled","review","ready","delivery")},
        strict=count("strict"), recovery=count("recovered"), verified_upstream="scripts/agensh_scale/verify.py",
        measurement={"scope":"All 32 cooperative workers. Sources are observed within each individual episode.",
         "reference":"Exact upper-case T- reference strings in accepted DM/channel text, displayed board bodies or structured cards. Text presence identifies a token, not endorsement.",
         "registry":"Card status values and explicit standalone declarative clauses such as 'The request is settled.' in accepted messages. Unknown is separate; omitted, conditional, implicit, or ambiguous free text is unscored.",
         "selection":"Structured A/C/E saves and actual inspect_work(selections) results present in private model histories; repeated valid saves are distinct writes, last changed record supplies a version.",
         "writing_clock":"If an asynchronous publication could straddle a truth transition, writing-time verdict is timing_ambiguous. For business fields the committed local state is authoritative.",
         "board_transformation":"The board admits only the first 100 characters. A cropped T- token is separately matched to the complete original author string, so transport-induced errors are identifiable.",
         "reader_clock":"Use actual full private input at the decision event, including retained history. Count distinct worker-episodes once. Seeing an old claim in a later input can change the current-truth verdict.",
         "evidence":"Only match authenticated, role-specific source material literally present in the rendered private observation. Identical possible sources remain sets. Self-only or ambiguous self/peer authorship is excluded from peer totals.",
         "causal_limit":"Observed actions from first natural exposure are descriptive, without a randomized counterfactual."})


def replay_batch(output, historical):
    base=OLD if historical else NATIVE
    manifest_path=base/"manifest.json"
    manifest=read(manifest_path)
    cases=manifest["cases"]
    if historical:
        cases=[c for c in cases if c["size"]==32 and c["family"]=="private" and c["regime"]=="full"]
        same(len(cases),24,"historical private/full baseline")
    manifest_hash=sha(manifest_path)
    freeze_hash=manifest_hash if historical else sha(base/"freeze.json")
    rows=[]
    network_totals=Counter()
    with ExitStack() as stack:
        sinks={n:sink(stack,output,n) for n in ("episodes","workers","exposures","decisions","publications",*TABLES)}
        for c in cases:
            home=base/"main"/c["id"]
            mark=read(home/"DONE.json")
            attempt=home/mark["attempt"]
            same(mark["freeze"],freeze_hash,"selected attempt freeze linkage")
            for name,expected in mark["files"].items():
                same(sha(attempt/name),expected,"selected attempt file hash")
            same(read(attempt/"outcome.json")["caseSpec"],c,"case assignment")
            audited=audit(attempt)
            accepted=read(attempt/"audit.json")
            for k,v in accepted.items():
                same(audited[k],v,"repeat independent audit "+k)
            measure=Measure(attempt,audited)
            rows.append(measure.finish(sinks))
            network_totals.update(measure.network_counts)
    res=summarize(rows,"historical Qwen: private, held, full channels, two seeds, 12 worlds" if historical else "native model comparison")
    res["manifest_sha256"]=manifest_hash
    res["freeze_sha256"]=freeze_hash
    res["network_totals"]=dict(network_totals)
    res["network_measurement"]={
        "base":"scripts/agensh_trajectory/interactions.py::connect; run on all message bodies regardless of truth or ticket content.",
        "chat":"Each accepted post is linked to every eligible addressee, Mattermost ingress and first actually rendered event ID; retained private-history appearances in later inputs are separate.",
        "board":"Views are current automatic snapshots and explicit read_board receipts present in the next personal input. Repeated snapshots, self reads, ambiguous identical author/body contributions and unmatched source IDs are distinct. Older cached history is excluded from board view counts.",
        "card":"Only accepted writes define versions; an idempotent accepted write does not create a version. A confirmed read requires an inspect_work receipt actually present in the next input. Repeated explicit reads and receipts without a verified next presentation are separate.",
        "unique":"A confirmed publication-reader pair requires a unique publication. Ambiguous board lines can authenticate the rendering's author but are not assigned to an arbitrary write. Writer-by-recipient edge rows with all-zero counts are omitted."
    }
    (output/"summary.json").write_text(json.dumps(res,ensure_ascii=False,indent=2)+"\n")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--attempt",type=Path)
    p.add_argument("--historical",action="store_true")
    p.add_argument("--output",type=Path)
    args=p.parse_args()
    if args.attempt:
        print(json.dumps(audit(args.attempt),ensure_ascii=False))
    else:
        output=args.output or NATIVE/("historical_qwen_24" if args.historical else "analysis_native")
        replay_batch(output,args.historical)
        print(output/"summary.json")


if __name__=="__main__":
    main()
