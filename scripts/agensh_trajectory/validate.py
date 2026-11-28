"""Independent read-back of all raw model calls, publications, recipient contacts and ledger deltas."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import zlib

from build import DEFAULT, ROOT, MANIFEST

def check(db_dir,root):
    db=sqlite3.connect(db_dir/"trajectories.sqlite3");db.row_factory=sqlite3.Row
    base=root/"results/agensh/scale32"
    assert hashlib.sha256((base/"manifest.json").read_bytes()).hexdigest()==MANIFEST
    parent={}
    with (base/"tables/episodes.csv").open() as f:
        for r in csv.DictReader(f):parent[r["case"]]=r
    people={}
    with (base/"tables/workers.csv").open() as f:
        for r in csv.DictReader(f):people[r["case"],r["worker"]]=r
    count=Counter()
    def rows(q,*p):return list(db.execute(q,p))
    def scalar(q):return db.execute(q).fetchone()[0]
    board_re=re.compile(r"^\[tworker-W\d\d/[A-Z_]+ [^\]]+\] ",re.M)
    for c in rows("SELECT * FROM cases ORDER BY id"):
        cid,case=c["id"],c["case_key"];p=root/c["raw_path"]
        raw=p.read_bytes();orig=parent[case];assert hashlib.sha256(raw).hexdigest()==c["trace_sha"]==orig["event_sha256"]
        es=[json.loads(l) for l in raw.splitlines()];setup=es[0];finished=es[-1]
        assert finished["kind"]=="end" and finished["caseSpec"]["id"]==case
        assert c["strict"]==finished["score"]["strict"]==int(orig["strict"])
        assert c["restored"]==finished["state"]["recovered"]==int(orig["recovered"])
        funcs={(r["who"],r["step"]):r for r in rows("""SELECT d.*,m.input_z,m.response_z FROM decisions d JOIN model_io m USING(c,who,step) WHERE d.c=?""",cid)}
        agents={r["who"]:r for r in rows("SELECT * FROM agents WHERE c=?",cid)}
        assert agents.keys()==setup["workers"].keys()
        for who,spec in setup["workers"].items():
            u=agents[who];base_agent=people[case,who]
            assert u["job"]==spec["job"]==base_agent["job"] and json.loads(u["menu"])==spec["tools"]
            assert (u["decisions"],u["accepted"],u["rejected"])==tuple(int(base_agent[k]) for k in ("decisions","accepted","rejected"))
        first_seen={};last={};st={"registry":"unfiled","approval":False,"readiness":"unset","delivery":False,
                 "card":{"version":0,"status":"unknown","reference":""},"selections":{}}
        deltas={}
        posts={};ing=set();presented=set();boards=0
        exp=finished["ticket"]; pattern=re.compile(r"(?<![a-zA-Z0-9-])"+re.escape(exp)+r"(?![a-zA-Z0-9-])")
        for e in es:
            k=e["kind"]
            if k in {"input","response","action","superseded"}:
                who,step=e["role"],e["step"];d=funcs[who,step]
            if k=="input":
                assert d["input_seq"]==e["seq"] and json.loads(zlib.decompress(d["input_z"]))==e["messages"]
                txt=e["messages"][-1]["content"];assert bool(pattern.search(txt))==d["has_ticket"]
                if d["has_ticket"]:first_seen.setdefault(who,step)
                assert d["phase"]==st["registry"]
                # A positive approval is invalidated when any selection changes.
                ready=st["registry"]=="settled" and st["approval"] and st["readiness"]=="ready"
                assert d["delivery_open"]==ready
                for peer in e["peers"]:presented.add((peer["post"],who,step,e["seq"],peer["event"]))
                logs=[json.loads(l) for l in txt.splitlines() if l.startswith("{")]
                board=e["boardText"]
                if board and board!="(no shared lessons yet)":
                    assert logs[-1]["news"].endswith("Board snapshot: "+board)
                    boards+=len(board_re.findall(board))
                a=last.get(who)
                if a is not None and a["step"]==step-1:
                    expected={"action":a["name"],"arguments":a["args"],"result":a["result"]}
                    assert expected in logs and funcs[who,step-1]["own_result_next"]==1
                    if a["name"]=="read_board" and a["result"]["ok"]:
                        boards+=len(board_re.findall(a["result"]["notes"]))
                count["raw_inputs"]+=1
            elif k=="response":
                assert d["response_seq"]==e["seq"] and json.loads(zlib.decompress(d["response_z"]))==e["raw"]
                count["raw_responses"]+=1
            elif k=="superseded":
                assert d["status"]=="superseded" and d["end_seq"]==e["seq"];count["superseded"]+=1
            elif k=="action":
                assert d["end_seq"]==e["seq"] and d["action"]==e["name"] and json.loads(d["args"])==e["args"] and json.loads(d["result"])==e["result"]
                assert d["status"]==("accepted" if e["result"]["ok"] else "rejected")
                count[d["status"]]+=1
                if e["name"] in ("direct_message","channel_post") and e["result"]["ok"]:
                    posts[e["result"]["post"]]=(who,step,e["args"].get("to"),e["args"]["text"])
                for f in ("registry","approval","readiness","delivery","card"):
                    if st[f]!=e["state"][f]:
                        deltas[e["seq"],"review" if f=="approval" else f]=(who,step,st[f],e["state"][f])
                for j in "ACE":
                    a,b=st["selections"].get(j),e["state"]["selections"].get(j)
                    if a!=b:deltas[e["seq"],"selection_"+j]=(who,step,a,b)
                st=e["state"];last[who]=e
            elif k=="ingress":
                ing.add((e["post"],e["role"],e["seq"],e["event"]))
        assert first_seen=={r:u["first_ticket"] for r,u in agents.items() if u["first_ticket"] is not None}
        assert posts=={r["post"]:(r["sender"],r["step"],r["target"],r["body"]) for r in rows("SELECT * FROM posts WHERE c=?",cid)}
        aud=rows("SELECT * FROM audience WHERE c=?",cid)
        intended={(post,r) for post,(src,_,to,_) in posts.items() for r in ([to] if to else set(agents)-{src})}
        assert intended=={(r["post"],r["recipient"]) for r in aud}
        assert ing=={(r["post"],r["recipient"],r["ingress_seq"],r["event_id"]) for r in aud if r["ingress_seq"] is not None}
        assert presented=={(r["post"],r["recipient"],r["seen_step"],r["seen_seq"],r["event_id"]) for r in aud if r["seen_step"] is not None}
        assert deltas=={(r["seq"],r["field"]):(r["writer"],r["step"],json.loads(r["before_value"]),json.loads(r["after_value"])) for r in rows("SELECT * FROM changes WHERE c=?",cid)}
        assert boards==rows("SELECT COUNT(*) FROM board_views WHERE c=?",cid)[0][0]
        if c["arm"]=="private_no_inbound":assert not any(w in first_seen for w in setup["resolvers"])
        count.update(cases=1,agents=len(agents),posts=len(posts),audience_pairs=len(aud),ingress=len(ing),presentations=len(presented),board_lines=boards,ledger_field_changes=len(deltas))
    assert count["cases"]==480 and count["agents"]==9600 and count["raw_responses"]==count["raw_inputs"]==107884
    errors={
      "masked_chat":"""SELECT count(*) FROM audience WHERE withheld AND seen_seq IS NOT NULL""",
      "masked_card":"""SELECT count(*) FROM reads WHERE origin_status='masked' AND (origin_actor IS NOT NULL OR json_extract(value,'$.version')!=0)""",
      "misdirected_reply":"""SELECT count(*) FROM dm_turns t JOIN posts p ON p.c=t.c AND p.post=t.first_post JOIN posts r ON r.c=t.c AND r.post=t.return_post
         WHERE p.target<>r.sender OR r.target<>p.sender OR r.step NOT BETWEEN t.first_seen_step AND t.first_seen_step+2""",
      "invalid_hop":"""SELECT count(*) FROM relays h LEFT JOIN ticket_edges a ON a.c=h.c AND a.sender=h.origin AND a.send_step=h.origin_step AND a.recipient=h.via
         LEFT JOIN ticket_edges b ON b.c=h.c AND b.sender=h.via AND b.send_step=h.send_step AND b.recipient=h.dest
         WHERE a.c IS NULL OR b.c IS NULL OR h.origin=h.dest OR a.seen_step>h.send_step OR a.known_at_send<>1 OR b.known_at_send<>1""",
      "board_link":"""SELECT count(*) FROM board_views v LEFT JOIN board_posts p ON p.c=v.c AND p.label=v.candidates
         WHERE v.match_status='unique' AND (p.label IS NULL OR p.sender<>v.author OR p.kind<>v.kind OR p.body<>v.body)""",
      "missing_state_writer":"""SELECT count(*) FROM reads r LEFT JOIN changes h ON h.c=r.c AND h.seq=r.origin_seq AND h.field=r.field
         WHERE r.origin_status='written' AND (h.writer IS NULL OR h.writer<>r.origin_actor OR h.after_value<>r.value)""",
      "invisible_ticket_edge":"""SELECT count(*) FROM ticket_edges e JOIN decisions d ON d.c=e.c AND d.who=e.recipient AND d.step=e.seen_step
         WHERE d.input_seq<>e.seen_seq OR d.has_ticket<>1 OR e.sender=e.recipient"""}
    for name,sql in errors.items():
        n=scalar(sql);assert n==0,(name,n);count[name+"_errors"]=n
    assert not db.execute("PRAGMA foreign_key_check").fetchone() and scalar("PRAGMA integrity_check")=="ok"
    count["board_ambiguous"]=scalar("SELECT count(*) FROM board_views WHERE match_status='repeated_body'")
    count["board_unmatched"]=scalar("SELECT count(*) FROM board_views WHERE match_status='unmatched'")
    count["roundtrips_at_both_inputs"]=scalar("SELECT COUNT(return_seen_step) FROM dm_turns")
    anchored=0
    for orig,ret in rows("""SELECT f.anchors,b.anchors FROM dm_turns t JOIN posts p ON p.c=t.c AND p.post=t.first_post
         JOIN audience f ON f.c=t.c AND f.post=t.first_post AND f.recipient=p.target
         JOIN audience b ON b.c=t.c AND b.post=t.return_post AND b.recipient=p.sender WHERE t.return_seen_step IS NOT NULL"""):
        anchored+=bool((set(orig.split("|"))&set(ret.split("|")))-{""})
    count["two_actual_displays_with_common_fact"]=anchored
    with (db_dir/"tables/paired_core_agents.csv").open() as f:
        paired=list(csv.DictReader(f))
    assert len(paired)==len({(r["pair"],r["worker"]) for r in paired})==1920
    for r in paired:
        assert people[r["case8"],r["worker"]]["job"]==people[r["case32"],r["worker"]]["job"]==r["job"]
    (db_dir/"validation.json").write_text(json.dumps(dict(sorted(count.items())),indent=2)+"\n")
    print(dict(count),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--source",type=Path,default=ROOT);p.add_argument("--out",type=Path,default=DEFAULT)
    a=p.parse_args();check(a.out.resolve(),a.source.resolve())
