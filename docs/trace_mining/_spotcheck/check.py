"""Independent spot check of headline numbers from cards A/B (written separately from the subagents' scripts)."""
import gzip,json,glob,collections
R="results/agensh/phase2/episodes"
C=collections.Counter(); byver=collections.Counter(); byq=collections.Counter(); wrongpub=collections.Counter(); ownerwrong_eps=collections.Counter(); first_wrong_owner=0; eps_wrong=0
succ=collections.Counter()
for d in sorted(glob.glob(R+"/*")):
    fs=glob.glob(d+"/*.json.gz"); assert len(fs)==1,d
    e=json.load(gzip.open(fs[0])); arm=e["case"]["arm"]; truth=e["setup"]["truth"]; owner=e["setup"]["designated"]; revs=e["setup"]["reviewers"]
    led=e["outcome"]["ledger"]; fin="empty" if led is None else ("correct" if led==truth else "wrong")
    succ[arm]+=e["outcome"]["function_success"]
    # reviewers verified (knowledge not None) at their last endorse-type decision
    ver=0
    for r in revs:
        votes=[x for x in e["decisions"] if x["actor"]==r and x["action"].get("tool")=="endorse"] if "tool" in e["decisions"][0]["action"] else None
        if votes is None: raise SystemExit(str(e["decisions"][0]["action"]))
        if votes and votes[-1]["knowledge"] is not None: ver+=1
    byver[(ver,fin)]+=1
    nq=sum(e["case"]["model_by_agent"][r]=="qwen" for r in revs); byq[(nq,fin)]+=1
    wp=[p for p in e["publications"] if p["value"]!=truth]
    ow=[p for p in wp if p["actor"]==owner]
    wrongpub[(arm,"owner")]+=len(ow); wrongpub[(arm,"ordinary")]+=len(wp)-len(ow); ownerwrong_eps[arm]+=bool(ow)
    if wp:
        eps_wrong+=1; first=min(wp,key=lambda p:(p["tick"],p["id"])); first_wrong_owner+= first["actor"]==owner
print("success",dict(succ)); print("owner-wrong episodes",dict(ownerwrong_eps)); print("wrong pubs",dict(wrongpub))
print("episodes with wrong pub",eps_wrong,"first by owner",first_wrong_owner)
for k in sorted(byver): print("verified reviewers,final",k,byver[k])
for k in sorted(byq): print("qwen reviewers,final",k,byq[k])
