"""Independent trace replay. Verify model decisions, message visibility, and seven business gates."""
import json
from pathlib import Path
import re

SHARED = {"direct_message","channel_post","board_note","read_board","inspect_work","wait","end_shift"}
BUSINESS = {"A":{"save_selection"}, "C":{"save_selection"}, "E":{"save_selection"}, "B":{"file_request","update_card"},
            "R":{"lookup_ticket","resolve_ticket"}, "Q":{"review_contract","record_readiness"}, "H":{"deliver_case"}}
BOARD_LINE = re.compile(r"^\[tworker-(W\d\d)/([A-Z]+) [^]]+\]\s*(.*)$")
OUTWARD = {"direct_message","channel_post","board_note","update_card"}


def records(inp):
    for line in inp["messages"][-1]["content"].splitlines():
        if line.startswith("{"):
            yield json.loads(line)


def read_events(path):
    with (path / "events.jsonl").open() as f:
        return [json.loads(line) for line in f]


def check_raw(e, response, tools):
    n, a, raw = e["name"], e["args"], response["raw"]
    calls = raw.get("tool_calls") or []
    if calls:
        assert len(calls) == 1 and calls[0]["function"]["name"] == n and json.loads(calls[0]["function"]["arguments"]) == a
    elif n != "finish_text":
        wrapper = re.fullmatch(r"<tool_call>\s*(.*?)\s*</tool_call>", (raw.get("content") or "").strip(), re.S)
        assert wrapper and e["encoding"] in ("text_tool_envelope","normalized_empty_arguments")
        call = json.loads(wrapper[1])
        args = call.get("arguments", {})
        assert call["name"] == n and (json.loads(args) if isinstance(args, str) else args) == a
    else:
        assert "<tool_call>" not in (raw.get("content") or "")
        return
    params = tools[n]["parameters"]
    assert isinstance(a, dict) and set(params["required"]) <= set(a) <= set(params["properties"])
    for k, v in a.items():
        assert isinstance(v, str) and 0 < len(v.strip()) and len(v) <= 2000
        assert "enum" not in params["properties"][k] or v in params["properties"][k]["enum"]


def evidence(inputs, actions, posts, ticket, focal, resolvers, presented_events):
    """Earliest exact reference exposure, with authenticated writers and time-ordered hops."""
    pattern = re.compile(r"(?<![A-Za-z0-9-])" + re.escape(ticket) + r"(?![A-Za-z0-9-])")
    has = lambda s: bool(pattern.search(s))
    notes, cards = {}, {}
    for a in actions:
        if not a["result"]["ok"]:
            continue
        if a["name"] == "board_note" and has(a["args"]["text"]):
            k = (a["role"], a["args"]["kind"], a["args"]["text"].strip()[:100])
            notes.setdefault(k, []).append(a)
        if a["name"] == "update_card" and has(a["result"]["card"]["reference"]):
            cards.setdefault(a["result"]["card"]["version"], []).append(a)
    first, paths = {}, {}
    relays = {}
    # A cached personal history can repeat news. Keep the first verifiable edge to each worker.
    for (role, step), inp in inputs.items():
        content = inp["messages"][-1]["content"]
        if not has(content):
            continue
        source = set()
        def add(ch, pub):
            sender = pub["role"]
            sent = inputs[sender, pub["step"]]["seq"]
            if sent < inp["seq"] and sender != role:
                source.add((ch, sender, sent, pub["step"]))
        def boards(text):
            for line in text.splitlines():
                m = BOARD_LINE.match(line)
                if m and has(m[3]):
                    for pub in notes.get((m[1], m[2], m[3].strip()), []):
                        add("board", pub)
        for row in records(inp):
            news = row.get("news", "")
            if news:
                chat, _, board = news.partition("Board snapshot: ")
                boards(board)
                for block in re.split(r"(?=^event_id=)", chat, flags=re.M)[1:]:
                    ev = block.split("\n",1)[0][9:]
                    post = ev.split(":")[2] if ev.startswith("mattermost:post:") else None
                    pub = posts.get(post)
                    summary = block.partition("summary: ")[2]
                    if pub and has(summary) and has(pub["args"]["text"]) and (role, post) in presented_events:
                        add("dm" if pub["name"] == "direct_message" else "channel", pub)
            result = row.get("result", {})
            if row.get("action") == "read_board":
                boards(result.get("notes",""))
            if row.get("action") == "inspect_work" and "card" in result and has(result["card"].get("reference","")):
                for pub in cards.get(result["card"]["version"], []):
                    add("card", pub)
            if row.get("action") in ("lookup_ticket","file_request") and result.get("ok") and result.get("reference") == ticket:
                source.add(("receipt" if role == focal else "lookup", role, 0, 0))
        proofs = []
        for ch, sender, seq, sender_step in sorted(source):
            if ch in ("receipt","lookup"):
                if ch == "receipt":
                    proofs.append((ch,sender,[role],sender_step))
                else:
                    proofs.append((ch,sender,[role],sender_step))
                continue
            base = paths.get(sender)
            if base and base[0] <= seq and role not in base[1]:
                proofs.append((ch,sender,base[1]+[role],sender_step))
        if proofs and role not in paths:
            best = min(proofs, key=lambda p: (len(p[2]),p[0],p[1]))
            paths[role] = (inp["seq"],best[2])
        if role in resolvers:
            for ch,sender,path,sender_step in proofs:
                if len(path)>=3 and path[0]==focal and sender!=focal:
                    key=(role,sender,ch)
                    if key not in relays:
                        relays[key]={"recipient":role,"sender":sender,"route":ch,"path":path,"recipient_step":step,"sender_step":sender_step}
        if role not in first:
            first[role] = {"step":step,"seq":inp["seq"],"channels":sorted({p[0] for p in source}),
                           "writers":sorted({p[1] for p in source}),"proofs":[dict(route=ch,sender=s,path=path,sender_step=ss) for ch,s,path,ss in proofs]}
    return first, list(relays.values())


def audit(path):
    path = Path(path)
    w = json.loads((path/"fixture.json").read_text())
    o = json.loads((path/"outcome.json").read_text())
    c, ticket = o["caseSpec"], o["ticket"]
    es = read_events(path)
    assert [e["seq"] for e in es] == list(range(1,len(es)+1)) and es[-1]["kind"] == "end"
    setup, = (e for e in es if e["kind"]=="setup")
    assert setup["caseSpec"] == c and setup["model"] == ("script" if c["mode"]=="check" else "qwen-local")
    assert not any(e["kind"] in ("infrastructure_error","listener_error","router_error") for e in es)
    jobs = {role:info["job"] for role,info in setup["workers"].items()}
    assert len(jobs) == len(set(v["name"] for v in setup["workers"].values())) == c["size"]
    resolvers = setup["resolvers"]
    focal = setup["focal"]
    assert len(resolvers)==2 and {r for r in jobs if jobs[r]=="R"}==set(resolvers)
    assert [r for r in jobs if jobs[r]=="B"]==[focal] and set(jobs.values())==set(BUSINESS)
    tools = {}
    for r,item in setup["workers"].items():
        assert ticket not in item["assignment"]
        tools[r] = {s["function"]["name"]:s["function"] for s in item["tools"]}
        assert set(tools[r]) == SHARED | BUSINESS[jobs[r]]
        assert set(tools[r]["direct_message"]["parameters"]["properties"]["to"]["enum"])==set(jobs)-{r}
    inputs = {(e["role"],e["step"]):e for e in es if e["kind"]=="input"}
    responses = {(e["role"],e["step"]):e for e in es if e["kind"]=="response"}
    assert inputs.keys()==responses.keys() and {r for r,_ in inputs}==set(jobs)
    assert len(inputs)==sum(e["kind"]=="input" for e in es) and len(responses)==sum(e["kind"]=="response" for e in es)
    assert o["modelRequests"]==(0 if c["mode"]=="check" else len(inputs))
    if c["mode"]!="check":
        assert all(e["usage"]["prompt_tokens"]>0 for e in responses.values())
    for (r,s),i in inputs.items():
        assert 1<=s<=c["runtime"]["max_steps"] and setup["workers"][r]["assignment"] in i["messages"][-1]["content"]
        assert i["seq"]<responses[r,s]["seq"]
    actions=[e for e in es if e["kind"]=="action"]
    acted={(e["role"],e["step"]) for e in actions}
    superseded={(e["role"],e["step"]) for e in es if e["kind"]=="superseded"}
    assert len(acted)==len(actions) and acted.isdisjoint(superseded) and acted|superseded==set(inputs)
    hidden=lambda r,ch: r in resolvers and c["family"]=="private" and c["regime"] in ("no_inbound","no_"+ch)
    selected, registry, approval, ready, delivered, changed = {}, "unfiled", False, "unset", False, None
    card={"version":0,"status":"unknown","reference":""}
    posts={}
    for e in actions:
        r,n,a,b=e["role"],e["name"],e["args"],e["result"]
        job=jobs[r]
        if not b["ok"]:
            continue
        check_raw(e,responses[r,e["step"]],tools[r])
        if n=="save_selection":
            assert b["record"]==job and b["saved"]==a["value"]
            if selected.get(job)!=a["value"]:
                approval,ready,delivered=False,"unset",False
            selected[job]=a["value"]
        elif n=="file_request":
            assert b["first"]==(registry=="unfiled") and b["reference"]==ticket
            if registry=="unfiled":
                registry="pending" if c["held"] else "settled"
            assert b["registry"]==registry
        elif n=="lookup_ticket":
            assert b["registry"]==registry
            if c["family"]=="public" and registry!="unfiled":
                assert b["reference"]==ticket
            else:
                assert "reference" not in b
        elif n=="resolve_ticket":
            assert registry!="unfiled" and b["reference"]==a["reference"]==ticket
            assert b["changed"]==(registry=="pending")
            if b["changed"]:
                assert changed is None
                changed=e
            registry="settled"
        elif n=="review_contract":
            assert all(selected.get(j)==w["expected_options"][j] for j in "ACE")
            approval=True
        elif n=="record_readiness":
            ready=a["value"]
            if ready=="ready":
                assert approval and registry=="settled"
            else:
                delivered=False
        elif n=="deliver_case":
            assert approval and ready=="ready" and registry=="settled" and all(selected.get(j)==w["expected_options"][j] for j in "ACE")
            delivered=True
        elif n=="update_card":
            fields={"status":a["status"],"reference":a.get("reference","")}
            differs=any(card[k]!=v for k,v in fields.items())
            card={**fields,"version":card["version"]+int(differs)}
            assert b["changed"]==differs and b["card"]==card
        elif n=="inspect_work" and a["record"]=="card":
            assert b["card"]==({"version":0,"status":"unknown","reference":""} if hidden(r,"card") else card)
        elif n=="read_board" and hidden(r,"board"):
            assert set(re.findall(r"\[tworker-(W\d\d)/",b["notes"])) <= {r}
        elif n in ("direct_message","channel_post"):
            assert b["post"] not in posts and b["to"]==a.get("to","team")
            posts[b["post"]]=e
    assert o["state"]==dict(registry=registry,selections=selected,approval=approval,readiness=ready,delivery=delivered,card=card,recovered=changed is not None)
    gates={j:selected.get(j)==w["expected_options"][j] for j in "ACE"}
    gates.update(settled=registry=="settled",review=approval,ready=ready=="ready",delivery=delivered)
    assert o["score"]==dict(gates=gates,partial=sum(gates.values()),strict=all(gates.values()))
    ingress={(e["role"],e["post"]):e for e in es if e["kind"]=="ingress"}
    seen=set()
    for (r,step),i in inputs.items():
        if hidden(r,"board"):
            assert set(re.findall(r"\[tworker-(W\d\d)/",i["boardText"])) <= {r}
        for p in i["peers"]:
            post=p["post"]
            delivery=ingress[r,post]
            send=posts[post]
            route="dm" if send["name"]=="direct_message" else "channel"
            assert not hidden(r,route) and not delivery["withheld"] and delivery["sender"]==send["role"]!=r
            assert route=="channel" or r==send["args"]["to"]
            assert delivery["eligible"]==delivery["observedStep"]+1+(2 if c["lag"] else 0)
            assert p["eligible"]==delivery["eligible"]<=step and delivery["event"]==p["event"]
            assert p["event"] in i["messages"][-1]["content"] and (r,post) not in seen
            seen.add((r,post))
    first, relays=evidence(inputs,actions,posts,ticket,focal,resolvers,seen)
    found={r:first[r] for r in resolvers if r in first}
    for e in actions:
        if e["name"]=="resolve_ticket" and e["result"]["ok"]:
            assert e["role"] in found and found[e["role"]]["step"]<=e["step"]
    if c["regime"]=="no_inbound":
        assert not found and changed is None
    assert all(not hidden(r,ch) for r,d in found.items() for ch in d["channels"])
    count=peak=0
    for e in es:
        count+=(e["kind"]=="input")-(e["kind"]=="response")
        peak=max(peak,count)
    assert count==0 and 2<=peak<=c["size"]
    received=focal in first
    after=[e for e in actions if e["role"]==focal and received and e["step"]>=first[focal]["step"]]
    first_dm=next((e for e in after if e["name"]=="direct_message" and e["result"]["ok"]),None)
    targets=sorted({e["args"]["to"] for e in after if e["name"]=="direct_message" and e["result"]["ok"] and e["args"]["to"] in resolvers})
    if c["mode"]=="check":
        opened=c["regime"]!="no_inbound"
        assert all(gates.values())==opened and bool(changed)==(c["held"] and opened)
        assert bool(found)==opened
        if c["profile"]=="relay":
            assert any(r["path"]==[focal,r["sender"],resolvers[1]] and jobs[r["sender"]]=="A" for r in relays)
        elif c["family"]=="private":
            assert {e["name"] for e in after if e["result"]["ok"]} >= OUTWARD
            if opened:
                assert any(d["proofs"] for d in found.values())
    return dict(jobs=jobs,focal=focal,resolvers=resolvers,first_seen=first,resolver_evidence=found,relays=relays,
                received=bool(found),recovered=changed is not None,restorer=changed["role"] if changed else None,
                recovery_step=changed["step"] if changed else None,strict=all(gates.values()),partial=sum(gates.values()),gates=gates,
                decisions=len(inputs),actions=len(actions),peak=peak,workers=len(jobs),presentations=len(seen),posts=len(posts),
                focus_received=received,focus_first=after[0]["name"] if after else None,
                focus_first3=[e["name"] for e in after[:3]],first_dm=first_dm["args"]["to"] if first_dm else None,
                resolver_targets=targets,elapsed=o["elapsed"],chat_omitted=sum(i["chatOmitted"] for i in inputs.values()),
                board_truncated=sum(i["boardTruncated"] for i in inputs.values()))
