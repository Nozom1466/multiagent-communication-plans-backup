"""Summarize individual sequences, network exposure and environment work at their natural grains."""
import argparse
from collections import Counter, defaultdict
import csv
from itertools import takewhile
from pathlib import Path
import random
import sqlite3
import statistics

ROOT=Path(__file__).resolve().parents[2]
DEFAULT=ROOT/"results/agensh/trajectory"
GATE_WRITES="'file_request','resolve_ticket','save_selection','review_contract','record_readiness','deliver_case','update_card'"
TECH="'generation_limit','invalid_tool_envelope','invalid_tool_or_arguments','invalid_arguments_json'"
def write(path,rows):
    with path.open("w",newline="") as f:
        wr=csv.DictWriter(f,fieldnames=list(rows[0]));wr.writeheader();wr.writerows(rows)
def get(db,sql):
    return [dict(r) for r in db.execute(sql)]
def fill(base,updates,zero):
    by_key={(r["c"],r["who"]):r for r in updates}
    for row in base:
        extra=by_key.get((row["c"],row["who"]),{})
        row.update({k:extra.get(k,0) for k in zero.split()})
def enrich(teams,db,sql,fields):
    by={r["c"]:r for r in get(db,sql)}
    for r in teams:
        for k in fields.split():r[k]=by.get(r["c"],{}).get(k,0)

def summarize(path):
    db=sqlite3.connect(path/"trajectories.sqlite3");db.row_factory=sqlite3.Row
    folder=path/"tables";folder.mkdir(exist_ok=True)
    people=get(db,"""SELECT a.c,k.case_key,k.arm,k.size,k.world,k.seed,a.who,a.job,a.added,a.decisions,a.accepted,a.rejected,a.superseded,
      a.stop,a.first_ticket,a.first_pending,a.repeats,a.max_run,a.sequence FROM agents a JOIN cases k ON k.id=a.c ORDER BY a.c,a.who""")
    fill(people,get(db,"""SELECT c,writer who,COUNT(*) field_changes,SUM(gate_delta=1) gates_opened,SUM(gate_delta=-1) gates_closed
        FROM changes GROUP BY c,writer"""),"field_changes gates_opened gates_closed")
    fill(people,get(db,"""SELECT c,sender who,SUM(route='dm') dm_sent,SUM(route='channel') channel_sent,
        COUNT(DISTINCT target) dm_addresses FROM posts GROUP BY c,sender"""),"dm_sent channel_sent dm_addresses")
    fill(people,get(db,"""SELECT u.c,u.recipient who,SUM(p.route='dm') dm_seen,SUM(p.route='channel') channel_seen,
      COUNT(DISTINCT p.sender) chat_sources FROM audience u JOIN posts p USING(c,post) WHERE u.seen_step IS NOT NULL
      GROUP BY u.c,u.recipient"""),"dm_seen channel_seen chat_sources")
    fill(people,get(db,"""SELECT c,reader who,COUNT(*) board_peer_displays,COUNT(DISTINCT author) board_peer_authors
      FROM board_views WHERE reader<>author GROUP BY c,reader"""),"board_peer_displays board_peer_authors")
    fill(people,get(db,"""SELECT c,reader who,COUNT(*) explicit_peer_values FROM reads WHERE origin_actor<>reader AND seen_step IS NOT NULL
      GROUP BY c,reader"""),"explicit_peer_values")
    fill(people,get(db,f"""SELECT c,who,SUM(action='read_board' AND status='accepted') board_reads,
      SUM(action='board_note' AND status='accepted') board_writes,SUM(action='inspect_work' AND json_extract(args,'$.record')='card' AND status='accepted') card_reads,
      SUM(action='update_card' AND status='accepted') card_writes,SUM(action IN ({GATE_WRITES}) AND status='accepted') accepted_writes
      FROM decisions GROUP BY c,who"""),"board_reads board_writes card_reads card_writes accepted_writes")
    fill(people,get(db,"SELECT c,via who,COUNT(*) verified_forward_edges FROM relays GROUP BY c,via"),"verified_forward_edges")
    directions=defaultdict(lambda:{"received":set(),"sent":set()})
    for row in get(db,"""SELECT DISTINCT p.c,p.sender,u.recipient FROM posts p JOIN audience u USING(c,post)
                         WHERE route='dm' AND seen_step IS NOT NULL"""):
        directions[row["c"],row["sender"]]["sent"].add(row["recipient"])
        directions[row["c"],row["recipient"]]["received"].add(row["sender"])
    gates=defaultdict(list)
    for row in get(db,"SELECT c,writer,step,field,gate_delta FROM changes WHERE gate_delta<>0 ORDER BY c,seq,field"):
        gates[row["c"],row["writer"]].append(f"{row['step']} {row['field']} {row['gate_delta']:+d}")
    rejections={}
    for row in get(db,"""SELECT d.c,d.who,d.step,d.action,d.reason,n.action next_action,n.status next_status
                FROM decisions d LEFT JOIN decisions n ON n.c=d.c AND n.who=d.who AND n.step=d.step+1
                WHERE d.status='rejected' ORDER BY d.c,d.who,d.step"""):
        rejections.setdefault((row["c"],row["who"]),row)
    follow={(r["c"],r["who"]):r for r in get(db,"""SELECT a.c,a.who,p.action on_pending,t.action on_ticket
                FROM agents a LEFT JOIN decisions p ON p.c=a.c AND p.who=a.who AND p.step=a.first_pending
                LEFT JOIN decisions t ON t.c=a.c AND t.who=a.who AND t.step=a.first_ticket""")}
    for p in people:
        k=p["c"],p["who"];rc=rejections.get(k,{})
        p["board_only_14"]=int(p["decisions"]==14 and p["board_reads"]==14)
        p["dm_visible_to"]="|".join(sorted(directions[k]["sent"]))
        p["dm_seen_from"]="|".join(sorted(directions[k]["received"]))
        p["gate_events"]="|".join(gates[k])
        p["action_on_first_personal_hold"]=follow[k]["on_pending"]
        p["action_on_first_ticket"]=follow[k]["on_ticket"]
        p["first_rejected_step"]=rc.get("step")
        p["first_rejected_action"]=rc.get("action")
        p["first_rejection_reason"]=rc.get("reason")
        p["next_after_first_rejection"]=rc.get("next_action") or rc.get("next_status")
        tail=f"首次被拒在第 {rc['step']} 步，随后执行 {rc.get('next_action') or rc.get('next_status') or '无后续决策'}。" if rc else ""
        p["trajectory_zh"]=(f"{p['decisions']} 次决策中，{p['accepted']} 次获接受，{p['rejected']} 次被拒，{p['superseded']} 次未执行。"
             f"实际看到 {p['dm_seen']} 条私信与 {p['channel_seen']} 条群聊。本人发布 {p['board_writes']} 条公告，"
             f"引起 {p['field_changes']} 次账本或共享卡字段变化，满足 {p['gates_opened']} 项次业务门槛。"+tail)
    write(folder/"agents.csv",people)

    mapped={r["case_key"]:r["pair_key"] for r in get(db,"SELECT case_key,pair_key FROM cases")}
    core={(mapped[x["case_key"]],x["who"],x["size"]):x for x in people if not x["added"]}
    pairs=[]
    for (pair,who,sz),x in sorted(core.items()):
        if sz!=8:continue
        y=core[pair,who,32];assert x["job"]==y["job"]
        left=x["sequence"].split(" → ");right=y["sequence"].split(" → ")
        n=sum(1 for _ in takewhile(lambda z:z[0]==z[1],zip(left,right)))
        row=dict(pair=pair,arm=x["arm"],world=x["world"],seed=x["seed"],worker=who,job=x["job"],case8=x["case_key"],case32=y["case_key"],
                 common_prefix_actions=n,first_action_diff=int(left[0]!=right[0]),first_different_step=n+1 if left!=right else None,
                 action8_at_difference=left[n] if n<len(left) else None,action32_at_difference=right[n] if n<len(right) else None)
        for metric in ("decisions","board_reads","board_only_14","dm_sent","dm_seen","field_changes","gates_opened","first_ticket","stop"):
            row[metric+"_8"]=x[metric];row[metric+"_32"]=y[metric]
        pairs.append(row)
    assert len(pairs)==1920
    write(folder/"paired_core_agents.csv",pairs)
    teams=get(db,"""SELECT id c,case_key,pair_key,world,seed,size,arm,restored,strict,terminal FROM cases ORDER BY id""")
    persons=defaultdict(list)
    for row in people:persons[row["c"]].append(row)
    for r in teams:
        ps=persons[r["c"]]
        for k in ("decisions","accepted","rejected","superseded","repeats","field_changes","gates_opened","gates_closed",
                  "dm_sent","channel_sent","dm_seen","channel_seen","board_reads","board_writes","card_reads","card_writes","explicit_peer_values"):
            r[k]=sum(x[k] for x in ps)
        r["board_only_14"]=sum(x["board_only_14"] for x in ps)
        r["contributors"]=sum(x["gates_opened"]>0 for x in ps)
        r["extra_contributors"]=sum(x["gates_opened"]>0 and x["added"] for x in ps)
        r["no_outgoing_chat"]=sum(x["dm_sent"]+x["channel_sent"]==0 for x in ps)
        r["saw_any_chat"]=sum(x["dm_seen"]+x["channel_seen"]>0 for x in ps)
        r["agents_saw_ticket"]=sum(x["first_ticket"] is not None for x in ps)
        recovery=[x for x in ps if x["job"]=="R"]
        r["resolver_dm_seen"]=sum(x["dm_seen"] for x in recovery)
        r["resolver_channel_seen"]=sum(x["channel_seen"] for x in recovery)
        r["resolver_board_displays"]=sum(x["board_peer_displays"] for x in recovery)
        r["resolver_seen_ticket"]=int(any(x["first_ticket"] is not None for x in recovery))
    enrich(teams,db,"""SELECT c,count(*) dm_dyads FROM (SELECT DISTINCT p.c,p.sender,u.recipient FROM posts p JOIN audience u USING(c,post)
         WHERE route='dm' AND seen_seq IS NOT NULL) GROUP BY c""","dm_dyads")
    enrich(teams,db,"""SELECT c,count(*) reverse_dms,sum(return_seen_step IS NOT NULL) dm_roundtrips,
         sum(return_seen_step IS NOT NULL AND shared_anchors<>'') anchored_roundtrips FROM dm_turns GROUP BY c""",
            "reverse_dms dm_roundtrips anchored_roundtrips")
    enrich(teams,db,"""SELECT c,count(*) board_reached FROM (SELECT DISTINCT c,candidates FROM board_views
         WHERE match_status='unique' AND author<>reader) GROUP BY c""","board_reached")
    enrich(teams,db,"""SELECT c,count(*) card_changed FROM changes WHERE field='card' GROUP BY c""","card_changed")
    enrich(teams,db,"""SELECT c,count(*) card_reached FROM (SELECT DISTINCT c,origin_seq FROM reads
         WHERE field='card' AND origin_actor<>reader AND seen_step IS NOT NULL) GROUP BY c""","card_reached")
    enrich(teams,db,"""SELECT c,count(*) distinct_relay_targets,max(new_to_dest) any_novel_relay FROM
       (SELECT c,dest,max(new_to_dest) new_to_dest FROM relays GROUP BY c,dest) GROUP BY c""","distinct_relay_targets any_novel_relay")
    enrich(teams,db,"""SELECT d.c, sum(d.delivery_open) open_H_decisions, max(d.delivery_open) open_H_input,
      sum(d.delivery_open AND d.status='accepted' AND d.action='deliver_case') delivered_on_open_input,
      sum(d.delivery_open=0 AND d.status='accepted' AND d.action='deliver_case') delivered_inflight
      FROM decisions d JOIN agents a USING(c,who) WHERE a.job='H' GROUP BY d.c""",
      "open_H_decisions open_H_input delivered_on_open_input delivered_inflight")
    enrich(teams,db,"""SELECT c,1 ever_ready FROM changes WHERE field='readiness' AND after_value='"ready"' GROUP BY c""","ever_ready")
    enrich(teams,db,"""SELECT h.c, max(a.added) extra_final_deliverer FROM changes h JOIN agents a ON a.c=h.c AND a.who=h.writer
          WHERE h.field='delivery' AND h.gate_delta=1 GROUP BY h.c""","extra_final_deliverer")
    enrich(teams,db,f"""SELECT d.c,COUNT(*) unchanged_writes FROM decisions d WHERE action IN ({GATE_WRITES}) AND status='accepted'
          AND NOT EXISTS (SELECT 1 FROM changes h WHERE h.c=d.c AND h.seq=d.end_seq) GROUP BY d.c""","unchanged_writes")
    for r in teams:
        r["dm_density"]=r["dm_dyads"]/(r["size"]*(r["size"]-1))
        r["no_chat_sender_share"]=r["no_outgoing_chat"]/r["size"]
    write(folder/"teams.csv",teams)

    # Rows are counted at decision grain even when multiple current messages arrived together.
    prefix="""WITH exposure AS (SELECT u.c,u.recipient who,u.seen_step step,MAX(p.route='dm') dm,MAX(p.route='channel') ch FROM audience u
       JOIN posts p USING(c,post) WHERE u.seen_step IS NOT NULL GROUP BY u.c,u.recipient,u.seen_step) """
    sql=prefix+"""SELECT k.arm,k.size,a.job,d.phase,
       CASE WHEN e.dm AND e.ch THEN 'both' WHEN e.dm THEN 'dm' WHEN e.ch THEN 'channel' ELSE 'none' END new_chat,
       d.category,COALESCE(d.action,'superseded') action,d.status,count(*) decisions
       FROM decisions d JOIN agents a USING(c,who) JOIN cases k ON k.id=d.c LEFT JOIN exposure e USING(c,who,step)
       GROUP BY 1,2,3,4,5,6,7,8 ORDER BY 1,2,3,4,5,6,7,8"""
    write(folder/"decisions_by_context.csv",get(db,sql))
    write(folder/"transitions.csv",get(db,"""SELECT k.arm,k.size,a.job,d.phase,coalesce(d.previous_action,'start') previous_action,
         coalesce(d.action,'superseded') next_action,count(*) transitions FROM decisions d JOIN agents a USING(c,who)
         JOIN cases k ON k.id=d.c GROUP BY 1,2,3,4,5,6 ORDER BY 1,2,3,4,5,6"""))
    write(folder/"after_rejection.csv",get(db,f"""SELECT k.arm,k.size,a.job,
         CASE WHEN d.reason IN ({TECH}) THEN 'interface' ELSE 'business' END reason_type, d.action,d.reason,
         CASE WHEN n.step IS NULL THEN 'no_next_input' WHEN n.status='superseded' THEN 'next_not_executed' WHEN n.repeated THEN 'same_tool_args'
           WHEN n.action=d.action THEN 'same_tool_new_args' ELSE 'different_action' END following,
         coalesce(n.action,'none') next_action,count(*) events FROM decisions d JOIN cases k ON k.id=d.c JOIN agents a USING(c,who)
         LEFT JOIN decisions n ON n.c=d.c AND n.who=d.who AND n.step=d.step+1 WHERE d.status='rejected'
         GROUP BY 1,2,3,4,5,6,7,8 ORDER BY 1,2,3,4,5,6,7,8"""))
    write(folder/"after_personal_hold.csv",get(db,"""SELECT k.arm,k.size,a.job,d.category,coalesce(d.action,'superseded') choice,d.status,
         count(*) people FROM agents a JOIN decisions d ON d.c=a.c AND d.who=a.who AND d.step=a.first_pending
         JOIN cases k ON k.id=a.c GROUP BY 1,2,3,4,5,6 ORDER BY 1,2,3,4,5,6"""))
    write(folder/"role_contacts.csv",get(db,"""SELECT k.arm,k.size,s.job sender_job,r.job recipient_job,p.route,u.disposition,
         count(*) recipient_opportunities,sum(u.seen_step IS NOT NULL AND instr('|'||u.anchors||'|','|ticket|')>0) visible_with_ticket
         FROM audience u JOIN posts p USING(c,post) JOIN cases k ON k.id=u.c
         JOIN agents s ON s.c=u.c AND s.who=p.sender JOIN agents r ON r.c=u.c AND r.who=u.recipient
         GROUP BY 1,2,3,4,5,6 ORDER BY 1,2,3,4,5,6"""))
    write(folder/"environment_reads.csv",get(db,"""SELECT k.arm,k.size,a.job,r.field,r.origin_status,
         CASE WHEN origin_actor IS NULL THEN 'none' WHEN origin_actor=reader THEN 'self' ELSE 'other' END writer,
         count(*) returned,sum(seen_step IS NOT NULL) entered_model
         FROM reads r JOIN cases k ON k.id=r.c JOIN agents a ON a.c=r.c AND a.who=r.reader GROUP BY 1,2,3,4,5,6 ORDER BY 1,2,3,4,5,6"""))
    write(folder/"environment_changes.csv",get(db,"""SELECT k.arm,k.size,a.job,a.added,h.field,h.gate_delta,count(*) changes
         FROM changes h JOIN cases k ON k.id=h.c JOIN agents a ON a.c=h.c AND a.who=h.writer
         GROUP BY 1,2,3,4,5,6 ORDER BY 1,2,3,4,5,6"""))
    groups=defaultdict(list)
    for p in people:
        for arm in ("all",p["arm"]):groups[arm,p["size"],p["job"],p["added"]].append(p)
    roles=[]
    for (arm,sz,j,added),ps in sorted(groups.items()):
        d=dict(arm=arm,size=sz,job=j,added=added,agents=len(ps),median_steps=statistics.median(x["decisions"] for x in ps))
        for key in ("decisions","rejected","superseded","gates_opened","field_changes","dm_sent","dm_seen","channel_sent","board_reads","board_writes","explicit_peer_values","repeats"):
            d[key]=sum(x[key] for x in ps)
        d["gate_contributors"]=sum(x["gates_opened"]>0 for x in ps)
        d["saw_ticket"]=sum(x["first_ticket"] is not None for x in ps)
        roles.append(d)
    write(folder/"roles.csv",roles)
    paired_effects(folder,teams)
    db.close()

def paired_effects(folder,teams):
    by={(r["pair_key"],r["size"]):r for r in teams}
    rng=random.Random(60629)
    draws=[Counter(rng.choices(range(12),k=12)) for _ in range(10000)]
    out=[]
    for arm in sorted({r["arm"] for r in teams}):
        base=[r for r in teams if r["size"]==8 and r["arm"]==arm];assert len(base)==24
        for metric in ("dm_density","no_chat_sender_share","dm_roundtrips","board_reached","card_reached","contributors",
                       "any_novel_relay","ever_ready","open_H_input","strict"):
            byworld=defaultdict(list);sm=[];lg=[]
            for s in base:
                l=by[s["pair_key"],32];assert (s["arm"],s["seed"],s["world"])==(l["arm"],l["seed"],l["world"])
                sm.append(s[metric]);lg.append(l[metric]);byworld[s["world"]].append(l[metric]-s[metric])
            assert len(byworld)==12 and all(len(v)==2 for v in byworld.values())
            means=[statistics.mean(byworld[k]) for k in sorted(byworld)]
            sample=sorted(sum(c*means[i] for i,c in draw.items())/12 for draw in draws)
            out.append(dict(arm=arm,metric=metric,pairs=24,worlds=12,mean8=statistics.mean(sm),mean32=statistics.mean(lg),
                            diff=statistics.mean(means),low=sample[249],high=sample[9749]))
    write(folder/"paired_effects.csv",out)
    contrasts=[]
    for size in (8,32):
        grid={(r["arm"],r["world"],r["seed"]):r for r in teams if r["size"]==size}
        changes=[("private_full",a) for a in sorted({k[0] for k in grid if k[0].startswith("private_no_")})]
        changes += [(f"public_normal_h{h}",f"public_delayed_h{h}") for h in (0,1)]
        for left,right in changes:
            pairs=[(r,grid[right,w,seed]) for (arm,w,seed),r in sorted(grid.items()) if arm==left]
            assert len(pairs)==24
            for key in ("resolver_dm_seen","resolver_channel_seen","resolver_board_displays","resolver_seen_ticket","strict"):
                groups=defaultdict(list)
                for x,y in pairs:groups[x["world"]].append(y[key]-x[key])
                assert len(groups)==12 and all(len(ds)==2 for ds in groups.values())
                means=[statistics.mean(groups[w]) for w in sorted(groups)]
                boot=sorted(sum(n*means[i] for i,n in draw.items())/12 for draw in draws)
                contrasts.append(dict(size=size,baseline=left,treatment=right,metric=key,pairs=24,
                      baseline_mean=statistics.mean(x[key] for x,y in pairs),treatment_mean=statistics.mean(y[key] for x,y in pairs),
                      diff=statistics.mean(means),low=boot[249],high=boot[9749]))
    write(folder/"channel_contrasts.csv",contrasts)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,default=DEFAULT);summarize(p.parse_args().out)
