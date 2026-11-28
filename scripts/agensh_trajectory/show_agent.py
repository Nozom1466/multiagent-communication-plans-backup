"""Inspect a named worker, its peers and the actual recorded input at any step."""
import argparse
import json
from pathlib import Path
import sqlite3
import zlib

DEFAULT=Path(__file__).resolve().parents[2]/"results/agensh/trajectory/trajectories.sqlite3"

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("case",nargs="?");p.add_argument("worker",nargs="?")
    p.add_argument("--step",type=int);p.add_argument("--raw",action="store_true")
    p.add_argument("--database",type=Path,default=DEFAULT)
    a=p.parse_args();db=sqlite3.connect(a.database.resolve().as_uri()+"?mode=ro",uri=True);db.row_factory=sqlite3.Row
    if not a.case:
        for r in db.execute("SELECT case_key FROM cases ORDER BY case_key"):print(r[0])
        return
    c=db.execute("SELECT * FROM cases WHERE case_key=?",(a.case,)).fetchone()
    if not c:p.error("Unknown case")
    print(f"{c['case_key']}  {c['size']} 人  账本恢复 {c['restored']}  严格交付 {c['strict']}")
    if not a.worker:
        for r in db.execute("SELECT who,job,added,decisions,stop FROM agents WHERE c=? ORDER BY who",(c["id"],)):
            print(*r)
        return
    key=c["id"],a.worker
    w=db.execute("SELECT * FROM agents WHERE c=? AND who=?",key).fetchone()
    if not w:p.error("Worker is not in this case")
    print(w["assignment"]);print(f"共 {w['decisions']} 步。首次见号 {w['first_ticket']}，结束记录 {w['stop']}。")
    steps=db.execute("SELECT * FROM decisions WHERE c=? AND who=? AND (? IS NULL OR step=?) ORDER BY step",(*key,a.step,a.step)).fetchall()
    if not steps:p.error("Step is outside this worker's trajectory")
    for d in steps:
        s=d["step"];args=json.loads(d["args"]) if d["args"] else None
        print(f"\n第 {s} 步  输入 #{d['input_seq']}  响应 #{d['response_seq']}  结果 #{d['end_seq']}  账本 {d['phase']}  输入含编号 {d['has_ticket']}")
        print(f"模型选择 {d['choice']}  执行 {d['action']}  {d['status']}  参数 {args}")
        if d["reason"]:print("回执原因",d["reason"])
        for x in db.execute("""SELECT p.sender,p.route,u.display,p.post FROM audience u JOIN posts p USING(c,post)
                    WHERE u.c=? AND u.recipient=? AND u.seen_step=? ORDER BY ingress_seq""",(*key,s)):
            print("新入站",x["sender"],x["route"],x["post"],x["display"])
        for x in db.execute("SELECT route,author,body,match_status,candidates FROM board_views WHERE c=? AND reader=? AND step=? ORDER BY route,ordinal",(*key,s)):
            print("可见公告",*x)
        for x in db.execute("SELECT field,before_value,after_value,gate_delta FROM changes WHERE c=? AND writer=? AND step=?",(*key,s)):
            print("造成的环境变化",*x)
        for x in db.execute("SELECT field,origin_status,origin_actor,origin_seq,seen_step FROM reads WHERE c=? AND reader=? AND step=?",(*key,s)):
            print("工具读取及后续可见步",*x)
        for x in db.execute("""SELECT p.route,p.target,count(u.recipient) audience,count(u.seen_step) seen FROM posts p JOIN audience u USING(c,post)
                    WHERE p.c=? AND p.sender=? AND p.step=? GROUP BY p.post""",(*key,s)):
            print("发出后",*x)
        if a.raw:
            inp,resp=db.execute("SELECT input_z,response_z FROM model_io WHERE c=? AND who=? AND step=?",(*key,s)).fetchone()
            for label,blob in (("原始模型输入",inp),("原始模型响应",resp)):
                print(label,json.dumps(json.loads(zlib.decompress(blob)),ensure_ascii=False,indent=2))
            print("实际工具回执",d["result"])
    db.close()

if __name__=="__main__":main()
