"""Native interaction evidence for every cooperative agent and every message body."""
from collections import Counter, defaultdict
import importlib.util
import json
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location("agensh_archived_interactions",ROOT/"scripts/agensh_trajectory/interactions.py")
legacy=importlib.util.module_from_spec(spec)
spec.loader.exec_module(legacy)
TABLES=("network_posts","network_audience","network_publications","network_reads","network_edges","network_cases")


def encoded(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":"))


def history(e):
    for row in e["messages"][-1]["content"].splitlines():
        if row.startswith("{"):
            yield json.loads(row)


def network(measure,sinks):
    m=measure
    ident=m.meta
    c=m.case
    def emit(table, **fields):
        sinks["network_"+table]({**ident,**fields})
    logs={k:list(history(i)) for k,i in m.inputs.items()}
    next_seen={}
    for (r,s),a in m.actions.items():
        recs=logs.get((r,s+1),[])
        own=next((v for v in reversed(recs) if "action" in v),None)
        target={"action":a.get("name"),"arguments":a.get("args"),"result":a["result"]}
        next_seen[r,s]=own==target if (r,s+1) in logs else None
    first_ticket={}
    ticket_re=re.compile(r"(?<![A-Za-z0-9-])"+re.escape(m.ticket)+r"(?![A-Za-z0-9-])")
    for (r,s),inp in m.inputs.items():
        if ticket_re.search(inp["messages"][-1]["content"]):
            first_ticket.setdefault(r,s)
    tables=defaultdict(list)
    cards=[]
    total=Counter()
    total["board_snapshot_model_inputs"]=len(m.inputs)
    total["board_snapshot_inputs_with_entries"]=sum(any(legacy.HEADER.match(line) for line in e["boardText"].splitlines()) for e in m.inputs.values())
    for (reader,s),act in m.actions.items():
        if act["name"]=="read_board" and act["result"]["ok"]:
            total["board_accepted_read_calls"]+=1
            if next_seen[reader,s]:
                total["board_read_receipts_verified_next_input"]+=1
                if not any(legacy.HEADER.match(line) for line in act["result"]["notes"].splitlines()):
                    total["board_empty_verified_read_receipts"]+=1
            else:
                total["board_read_receipts_without_next_prompt"]+=1
        if act["name"]!="inspect_work" or not act["result"]["ok"] or act["args"]["record"]!="card":
            continue
        card=act["result"]["card"]
        pub=m.by_version.get(card["version"])
        step=s+1 if next_seen[reader,s] else None
        origin="written" if pub else "initial"
        if m.roles[reader]=="R" and c["regime"] in ("no_card","no_inbound"):
            origin="masked"
        cards.append((reader,s,step,card,pub,origin))
        tables["reads"].append((c["id"],reader,s,"card",encoded(card),pub["seq"] if pub else None,pub["role"] if pub else None,origin,step))
    legacy.connect(tables,c["id"],c,m.inputs,m.responses,m.actions,m.log,m.roles,logs,next_seen,first_ticket,ticket_re,m.truth)
    edge=defaultdict(Counter)
    bypost={}
    for _,post,sender,step,seq,route,target,body,anchors,ask in tables["posts"]:
        bypost[post]=(sender,route)
        emit("posts",post=post,sender=sender,sender_job=m.roles[sender],sender_model=m.models[sender],
             sender_step=step,send_receipt_seq=seq,route=route,intended_recipient=target,body=body)
        total[route+"_published"]+=1
    presented={}
    for _,post,r,arrival,event,observed,eligible,withheld,step,seq,status,fragment,_ in tables["audience"]:
        sender,route=bypost[post]
        counts=edge[sender,r,route]
        counts["potential"]+=1
        counts[status]+=1
        counts["ingress"]+=int(arrival is not None)
        total[route+"_potential"]+=1
        total[route+"_ingress"]+=int(arrival is not None)
        total[route+"_"+status]+=1
        emit("audience",post=post,route=route,sender=sender,recipient=r,ingress_seq=arrival,event=event,
             observed_step=observed,eligible_step=eligible,withheld=withheld,first_presented_step=step,
             first_presented_seq=seq,status=status,rendered_fragment=fragment)
        if step is not None:
            presented[post,r]=step
    # A peer may see the same authenticated post again from its own prompt history.
    # Count each additional input once even if that input contains redundant copies.
    for (reader,step),recs in logs.items():
        signal_ids={mt[1] for row in recs if row.get("news") for mt in legacy.EVENT.finditer(row["news"])}
        for eid in signal_ids:
            post=eid.split(":")[2] if eid.startswith("mattermost:post:") else None
            if (post,reader) not in presented:
                total["unmatched_retained_chat_identifiers"]+=1
                continue
            initial=presented[post,reader]
            assert initial<=step
            if initial<step:
                sender,route=bypost[post]
                edge[sender,reader,route]["history_representations"]+=1
                total[route+"_history_representations"]+=1

    by_label=defaultdict(list)
    readers=defaultdict(set)
    possible_readers=defaultdict(set)
    pub_info={}
    for _,label,sender,step,seq,kind,body in tables["board_posts"]:
        by_label[sender,kind,label].append((seq,step))
        pub_info[seq]=dict(route="board",identifier=label,sender=sender,sender_step=step,
                           entry_kind=kind,stored_value=body,changed=None)
        total["board_published"]+=1
    for (sender,step),a in m.actions.items():
        if a["name"]=="update_card" and a["result"]["ok"]:
            card=a["result"]["card"]
            pub_info[a["seq"]]=dict(route="card",identifier=str(card["version"]),sender=sender,sender_step=step,
                entry_kind="status_card",stored_value=encoded(card),changed=a["result"]["changed"])
            total["card_accepted_writes"]+=1
            total["card_version_changes"]+=a["result"]["changed"]

    seen_view=set()
    def observation(route,source,reader,step,mode,source_step,ordinal,candidates,status,value,recipient_seq):
        cs=sorted(set(candidates))
        key=(route,reader,source,tuple(cs)) if cs else (route,reader,source,value,status)
        repeated=key in seen_view
        seen_view.add(key)
        total[route+"_"+status+"_views"]+=1
        total[route+"_"+mode+"_views"]+=1
        total[route+"_repeated_views"]+=repeated
        relation="initial_or_unknown" if source is None else "self" if source==reader else "peer"
        total[route+"_"+relation+"_views"]+=1
        if source is not None:
            counts=edge[source,reader,route]
            counts["source_presentations"]+=1
            counts[status+"_views"]+=1
            counts["repeat_presentations"]+=repeated
            counts[mode+"_views"]+=1
        if status=="unique":
            assert len(cs)==1 and pub_info[cs[0]]["sender"]==source
            readers[cs[0]].add(reader)
        if status=="ambiguous":
            for seq in cs: possible_readers[seq].add(reader)
        emit("reads",route=route,mode=mode,actor=reader,input_step=step,input_seq=recipient_seq,read_action_step=source_step,
             ordinal=ordinal,rendered_author=source,relation=relation,source_status=status,candidate_publication_seqs=encoded(cs),
             repeated_presentation=int(repeated),displayed_value=value)

    for _,reader,step,mode,ordinal,read_step,sender,kind,body,labels,match in tables["board_views"]:
        inp=m.inputs[reader,step]
        bound=m.actions[reader,read_step]["seq"] if mode=="requested" else inp["seq"]
        candidates=[seq for label in set(labels.split("|")) if label for seq,s in by_label[sender,kind,label]
                    if m.responses[sender,s]["seq"]<bound and pub_info[seq]["stored_value"]==body]
        # Repeated-body matching can match both a literal and the backend's (xN)
        # render. Labels from the frozen resolver cover both original spellings.
        if match=="repeated_body":
            candidates=[seq for label in set(labels.split("|")) if label for seq,s in by_label[sender,kind,label]
                        if m.responses[sender,s]["seq"]<bound and pub_info[seq]["stored_value"] in (body,legacy.DUP.sub("",body))]
        status="unique" if len(set(candidates))==1 else "ambiguous" if candidates else "unmatched"
        if match=="unique":
            assert status=="unique",(c["id"],reader,body,labels)
        observation("board",sender,reader,step,mode,read_step,ordinal,candidates,status,body,inp["seq"])

    for reader,s,step,card,pub,origin in cards:
        total["card_requested_reads"]+=1
        if step is None:
            total["card_receipts_without_next_prompt"]+=1
            emit("reads",route="card",mode="unpresented_receipt",actor=reader,input_step=None,input_seq=None,
                 read_action_step=s,ordinal=None,rendered_author=None,relation=None,source_status="no_next_receipt_evidence",
                 candidate_publication_seqs="[]",repeated_presentation=None,displayed_value=encoded(card))
            continue
        observation("card",pub["role"] if pub else None,reader,step,"requested",s,0,
                    [pub["seq"]] if pub else [],"unique" if origin=="written" else origin,encoded(card),m.inputs[reader,step]["seq"])

    for seq,p in pub_info.items():
        confirmed=readers[seq]; possible=possible_readers[seq]
        emit("publications",publication_seq=seq,**p,confirmed_peer_readers=encoded(sorted(confirmed-{p["sender"]})),
             author_seen=int(p["sender"] in confirmed),ambiguous_possible_peer_readers=encoded(sorted(possible-{p["sender"]})))
        for r in confirmed:
            edge[p["sender"],r,p["route"]]["unique_confirmed_publications"]+=1
        total[p["route"]+"_confirmed_publication_peer_edges"]+=len(confirmed-{p["sender"]})
    statuses=("potential","ingress","presented","withheld","no_ingress","no_later_eligible_input","eligible_unpresented",
              "history_representations","source_presentations","unique_views","ambiguous_views","unmatched_views",
              "snapshot_views","requested_views","repeat_presentations","unique_confirmed_publications")
    for (sender,reader,route),v in sorted(edge.items()):
        emit("edges",sender=sender,sender_model=m.models[sender],recipient=reader,recipient_model=m.models[reader],
             route=route,self_edge=int(sender==reader),**{k:v[k] for k in statuses})
    assert total["channel_potential"]==31*total["channel_published"]
    assert total["dm_potential"]==total["dm_published"]
    assert total["dm_presented"]+total["channel_presented"]==m.result["presentations"]
    for route in ("dm","channel"):
        assert sum(total[route+"_"+x] for x in ("presented","withheld","no_ingress","no_later_eligible_input","eligible_unpresented"))==total[route+"_potential"]
    assert total["card_requested_reads"]==total["card_requested_views"]+total["card_receipts_without_next_prompt"]
    assert total["board_accepted_read_calls"]==total["board_read_receipts_verified_next_input"]+total["board_read_receipts_without_next_prompt"]
    fields=(["unmatched_retained_chat_identifiers"]+[r+"_"+k for r in ("dm","channel") for k in
             ("published","potential","ingress","presented","withheld","no_ingress","no_later_eligible_input","eligible_unpresented","history_representations")]
            +["board_published","board_snapshot_model_inputs","board_snapshot_inputs_with_entries","board_accepted_read_calls",
              "board_read_receipts_verified_next_input","board_empty_verified_read_receipts","board_read_receipts_without_next_prompt",
              "card_accepted_writes","card_version_changes","card_requested_reads","card_receipts_without_next_prompt"]
            +[r+"_"+k for r in ("board","card") for k in ("unique_views","ambiguous_views","unmatched_views","initial_views","masked_views",
               "requested_views","snapshot_views","repeated_views","peer_views","self_views","initial_or_unknown_views","confirmed_publication_peer_edges")])
    row={k:total[k] for k in fields}
    emit("cases",**row)
    return row
