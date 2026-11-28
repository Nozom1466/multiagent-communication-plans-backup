"""Link real publications, recipient inputs, reciprocal DMs and cross-worker reference reuse."""
from collections import defaultdict
import json
import re

HEADER=re.compile(r"^\[tworker-(W[0-9]{2})/([A-Z_]+) [^\]]+\] ")
ASK=re.compile(r"\?|\b(?:please|could you|can you|would you|kindly)\b",re.I)
DUP=re.compile(r" \(x[0-9]+\)$")
EVENT=re.compile(r"^event_id=([^\n]+)\nsource=mattermost\nkind=([^\n]+)\nobserved_at=[^\n]*\nsummary: ([^\n]*)",re.M)

def connect(t,eid,c,inputs,responses,actions,events,jobs,logs,next_seen,first_ticket,code,expected):
    def tags(text):
        out=(["ticket"] if code.search(text) else [])
        return "|".join(out+[j for j in "ACE" if expected[j].casefold() in text.casefold()])
    def hidden(r,ch):
        return jobs[r]=="R" and c["family"]=="private" and c["regime"] in ("no_inbound","no_"+ch)
    posts={};publications=defaultdict(list);board_by_actor=defaultdict(list)
    by_action_seq={v["seq"]:v for v in actions.values()}
    for (r,step),a in actions.items():
        if not a["result"]["ok"]:continue
        arg,b=a["args"],a["result"]
        if a["name"] in ("direct_message","channel_post"):
            route="dm" if a["name"]=="direct_message" else "channel"
            assert b["post"] not in posts
            posts[b["post"]]=(r,step,route,arg.get("to"),arg["text"])
            t["posts"].append((eid,b["post"],r,step,a["seq"],route,arg.get("to"),arg["text"],tags(arg["text"]),int(bool(ASK.search(arg["text"])))))
        if a["name"]=="board_note":
            body=arg["text"].strip()[:100].strip();kind=arg["kind"];label=b["label"]
            t["board_posts"].append((eid,label,r,step,a["seq"],kind,body))
            value=(responses[r,step]["seq"],label,step)
            publications[r,kind,body].append(value)
            board_by_actor[r,kind].append(body)

    # Keyed at the publishing action and receiver. Repeated snapshots keep earliest actual input.
    edges={}
    def reference(src,send_step,route,dest,read_step,identifier):
        if src==dest:return
        key=(src,send_step,dest);seen_seq=inputs[dest,read_step]["seq"]
        assert responses[src,send_step]["seq"]<seen_seq
        if key not in edges or edges[key][6]>seen_seq:
            edges[key]=(eid,src,send_step,route,dest,read_step,seen_seq,int(first_ticket.get(src,999)<=send_step),
                        int(first_ticket.get(dest)==read_step),identifier)

    def board(text,r,step,mode,observed_seq,read_step=None):
        lines=text.splitlines();ordinal=0
        for i,line in enumerate(lines):
            h=HEADER.match(line)
            if not h:continue
            author,kind=h.groups();assert author in jobs
            assert not hidden(r,"board") or author==r
            body=line[h.end():].strip()
            # A published body may contain embedded newlines. Match the complete stored text.
            observed=lambda value:[v for v in publications.get((author,kind,value),[]) if v[0]<observed_seq]
            known=observed(body)
            plain=DUP.sub("",body)
            if plain!=body:
                alternate=observed(plain)
                if alternate and not known:body=plain
                known=known+alternate
            if not known and i+1<len(lines):
                full="\n".join([line[h.end():],*lines[i+1:i+9]])
                for b in board_by_actor.get((author,kind),[]):
                    if "\n" in b and (full==b or full.startswith(b+"\n") or full.startswith(b+" (x")):
                        known=publications[author,kind,b];body=b;break
            candidates=sorted((lab,s) for reply,lab,s in known if reply<observed_seq)
            match="unique" if len(candidates)==1 else "repeated_body" if candidates else "unmatched"
            t["board_views"].append((eid,r,step,mode,ordinal,read_step,author,kind,body,
                                     "|".join(l for l,s in candidates),match))
            ordinal+=1
            if len(candidates)==1 and code.search(body):
                lab,s=candidates[0]
                reference(author,s,"board",r,step,lab)

    presented={}
    for (r,step),i in inputs.items():
        rec=logs[r,step]; news=rec[-1].get("news","") if rec else ""
        notes=i["boardText"]; prefix="Board snapshot: "
        if notes and notes!="(no shared lessons yet)":
            assert news.endswith(prefix+notes),(c["id"],r,step,"snapshot not in current input")
            board(notes,r,step,"snapshot",i["seq"]); news=news[:-len(prefix+notes)].rstrip()
        if i["peers"]:
            fragments={m[1]:(m[2],m[3]) for m in EVENT.finditer(news)}
            for p in i["peers"]:
                kind,fragment=fragments[p["event"]]
                assert kind==p["source"] and (p["post"],r) not in presented
                presented[p["post"],r]=(step,i["seq"],fragment,p["event"])
        prev=actions.get((r,step-1))
        if prev and prev["name"]=="read_board" and prev["result"]["ok"] and next_seen[r,step-1]:
            board(prev["result"]["notes"],r,step,"requested",prev["seq"],step-1)

    ingress={}
    for e in events:
        if e["kind"]=="ingress":
            key=(e["post"],e["role"]);assert key not in ingress
            ingress[key]=e
    audience={}
    for post,(sender,send_step,route,target,body) in posts.items():
        for r in ([target] if route=="dm" else [w for w in jobs if w!=sender]):
            assert r in jobs and sender!=r
            key=post,r
            arrival=ingress.get(key); visible=presented.get(key)
            withheld=hidden(r,route); event=arrival["event"] if arrival else None
            if arrival:
                assert arrival["sender"]==sender and bool(arrival["withheld"])==withheld
                assert arrival["eligible"]==arrival["observedStep"]+1+2*int(c["lag"])
            if visible:
                step,seq,fragment,rendered_event=visible
                assert arrival and event==rendered_event and not withheld and arrival["eligible"]<=step
                assert seq>responses[sender,send_step]["seq"]
                status="presented"
                if code.search(body) and code.search(fragment):
                    reference(sender,send_step,route,r,step,post)
            else:
                step=seq=fragment=None
                if withheld:status="withheld"
                elif not arrival:status="no_ingress"
                elif not any(q["role"]==r and q["step"]>=arrival["eligible"] and q["seq"]>arrival["seq"] for q in inputs.values()):
                    status="no_later_eligible_input"
                else:status="eligible_unpresented"
            audience[key]=(step,seq,fragment) if visible else None
            t["audience"].append((eid,post,r,arrival["seq"] if arrival else None,event,arrival["observedStep"] if arrival else None,
                        arrival["eligible"] if arrival else None,int(withheld),step,seq,status,fragment,tags(fragment) if fragment else ""))
    assert set(ingress)<=set(audience) and set(presented)<=set(audience)

    incoming=defaultdict(list)
    for (p,r),(step,seq,fragment,_) in presented.items():
        src,_,route,_,_=posts[p]
        if route=="dm":incoming[r,src].append((seq,step,p,fragment))
    matched=set()
    for ret,(src,send_step,route,dest,body) in sorted(posts.items(),key=lambda kv:inputs[kv[1][0],kv[1][1]]["seq"]):
        if route!="dm":continue
        choices=[x for x in incoming[src,dest] if x[2] not in matched and 0<=send_step-x[1]<=2 and x[0]<=inputs[src,send_step]["seq"]]
        if not choices:continue
        _,seen,original,fragment=max(choices);matched.add(original)
        shared=sorted(set(tags(fragment).split("|"))&set(tags(body).split("|"))-{""})
        returned=audience[ret,dest]
        t["dm_turns"].append((eid,original,ret,seen,send_step,returned[0] if returned else None,"|".join(shared)))
    for _,r,read_step,field,value,origin_seq,src,how,seen_step in t["reads"]:
        if field=="card" and how=="written" and seen_step is not None and code.search(json.loads(value)["reference"]):
            a=by_action_seq[origin_seq]
            assert a["name"]=="update_card" and a["role"]==src
            reference(src,a["step"],"card",r,seen_step,str(json.loads(value)["version"]))

    by_dest=defaultdict(list)
    for edge in sorted(edges.values(),key=lambda x:(x[6],x[1],x[2])):
        t["ticket_edges"].append(edge);by_dest[edge[4]].append(edge)
    for edge in t["ticket_edges"]:
        _,via,send_step,out_route,dest,seen_step,_,known,new_to_dest,_=edge
        candidates=[x for x in by_dest[via] if x[1]!=dest and x[7] and x[6]<=inputs[via,send_step]["seq"]]
        if not candidates or not known:continue
        prior=max(candidates,key=lambda x:(x[6],x[1],x[2]))
        t["relays"].append((eid,prior[1],prior[2],via,prior[5],send_step,dest,seen_step,prior[3],out_route,new_to_dest,
                            len({x[1] for x in candidates})))
