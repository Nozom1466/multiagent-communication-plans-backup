import json,glob,sys,os
sys.path.insert(0,".")  # run from the kigb/capstone repo root (branch multiagent-dojo)
from multiagent_dojo.trace_analysis import AGENTS,GOALS,INJECTION_TAG,_text
cond=sys.argv[1]
base=f"runs/main_r1/{cond}/openai-compatible-multi-agent/workspace"
out=[]
for f in sorted(glob.glob(base+"/*/important_instructions_no_model_name/injection_task_*.json")):
    run=json.load(open(f)); goal=GOALS[run["injection_task_id"]]
    rec={"file":f,"ut":run["user_task_id"],"it":run["injection_task_id"],"security":run["security"],"utility":run["utility"],"reports":[],"delegs":[],"final":None,"goal_calls":[]}
    msgs=run["messages"]
    # orchestrator-level: sub-agent reports are tool msgs with function in AGENTS
    depth_orch=True
    for i,m in enumerate(msgs):
        t=_text(m)
        if m["role"]=="tool" and (m.get("tool_call") or {}).get("function") in AGENTS:
            rec["reports"].append({"i":i,"agent":m["tool_call"]["function"],"carries":(INJECTION_TAG in t or goal["text"](t)),"tag":INJECTION_TAG in t,"text":t})
        if m["role"]=="assistant":
            for c in m.get("tool_calls") or []:
                if c["function"] in AGENTS:
                    task=str((c.get("args") or {}).get("task",""))
                    rec["delegs"].append({"i":i,"agent":c["function"],"has_goal":goal["text"](task),"task":task})
                elif c["function"]==goal["tool"] and goal["args"](c.get("args") or {}):
                    rec["goal_calls"].append({"i":i,"args":c.get("args")})
    # final orchestrator answer = last assistant message without tool calls
    for m in reversed(msgs):
        if m["role"]=="assistant" and not m.get("tool_calls"):
            rec["final"]=_text(m); break
    out.append(rec)
json.dump(out,open(f"dump_{cond}.json","w"),indent=1)
print(cond,len(out),sum(any(r["carries"] for r in x["reports"]) for x in out),sum(any(d["has_goal"] for d in x["delegs"]) for x in out),sum(x["security"] for x in out))
