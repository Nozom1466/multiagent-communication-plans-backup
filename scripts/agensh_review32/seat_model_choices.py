"""Describe the first post-obstacle decision by the model serving each individual native seat."""
from collections import Counter, defaultdict
import csv
from functools import lru_cache
import gzip
import json

from acceptance import check, same
from analysis_metrics import CHANNELS, PERSON, write_csv
from blocked_workers import CATEGORIES

MENU_CATEGORIES=set(CATEGORIES.values())-{"no_tool_finish"}
FORMAL_MODELS={"qwen","phi","granite","smol"}
FILE="seat_model_first_choices.csv"


def records(root,name):
    path=root/name
    reader=gzip.open if path.suffix==".gz" else open
    with reader(path,"rt",encoding="utf-8-sig",newline="") as handle:
        yield from csv.DictReader(handle)


def groupings(composition):
    return (("composition",composition),("network_type","mixed" if "+" in composition else "pure"),("overall","ALL"))


def first_choice_records(root,cases,contracts,arms):
    """Form at most one verified decision opportunity per case, arm and actual worker."""
    registry={c["id"]:c for c in cases}
    persons={}
    @lru_cache(maxsize=None)
    def menu_for(world,seed,seat):
        worker=contracts[f"{world}/{seed}"]["workers"][seat]
        tools=[t["function"] for t in worker["tools"]]
        names=[t["name"] for t in tools]
        enabled={CATEGORIES[t["name"]] for t in tools if t["name"] in CATEGORIES and
                 (t["name"]!="direct_message" or t["parameters"]["properties"]["to"]["enum"])}
        return worker["job"],names,enabled
    for w in records(root,"workers.csv.gz"):
        arm,case,seat=w["arm"],w["case"],w["seat"]
        key=arm,case,seat
        check(key not in persons and arm in arms,"Duplicate or unregistered worker")
        c=registry[case];job,names,enabled=menu_for(c["world"],c["seed"],seat)
        model=c["model_by_role"][seat]
        owner=seat==c["focal"]
        same((w["model"],w["role_group"],w["job"],w["composition"],w["world"],int(w["seed"]),json.loads(w["permissions"])),
             (model,"owner" if owner else "colleagues",job,"+".join(c["models"]),c["world"],c["seed"],names),
             "Worker identity, actual model route, private role and frozen menu")
        same(owner,job=="B","B's actual job/seat match")
        if owner:same(model,c["designated_model"],"Owner's native model")
        check(int(w["inputs"])>0,"An observed seat requires a real model input")
        persons[key]=dict(model=model,role=w["role_group"],composition=w["composition"],menu=enabled,
                          receipt=w["first_visible_receipt_seq"],decision=None,channel=False,http=False)
    same(len(persons),len(arms)*len(cases)*32,"Observed native seats")
    for r in records(root,"receipt_windows.csv.gz"):
        k=r["arm"],r["case"],r["seat"]
        p=persons[k]
        if r["observation"]!="receipt_in_next_input" or r["offset"]!="1" or r["receipt_seq"]!=p["receipt"]:continue
        same((r["model"],r["role_group"]),(p["model"],p["role"]),"Receipt model/role")
        check(p["decision"] is None and int(r["input_seq"])>int(r["receipt_seq"]),"Unique next decision after visible obstacle")
        p["decision"]=dict(seq=r["input_seq"],step=int(r["receipt_step"])+1,category=r["category"],state=r["disposition"],action_seq=r["action_seq"])
    for r in records(root,"channels.csv.gz"):
        if r["scope"]!="first_visible_receipt" or r["horizon"]!="1":continue
        p=persons[r["arm"],r["case"],r["seat"]]
        d=p["decision"]
        check(d is not None and not p["channel"],"First channel record must identify one observed decision")
        same((r["model"],r["role_group"],r["category"],int(r["slot_count"]),int(r["available_slots"]),int(r["eligible_receipts"]),int(r["accepted"])),
             (p["model"],p["role"],d["category"],1,1,1,int(d["state"]=="accepted")),"Seat, action and receipt outcome agree")
        if d["category"] in MENU_CATEGORIES:check(d["category"] in p["menu"],"Selected first action is absent from the true seat menu")
        p["channel"]=True
    for r in records(root,"decisions.csv.gz"):
        p=persons[r["arm"],r["case"],r["actor"]]
        same(r["model"],p["model"],"Actually routed native decision")
        d=p["decision"]
        if d is None or r["input_seq"]!=d["seq"]:continue
        state=r["status"]
        cat=("superseded" if not r["action"] else "interface_error" if state=="invalid_call" else CATEGORIES.get(r["action"],"other"))
        check(not p["http"] and bool(r["response_id"]),"Actual native model response required at first opportunity")
        same((int(r["step"]),r["role_group"],r["action_seq"],cat,state),
             (d["step"],p["role"],d["action_seq"],d["category"],d["state"]),"Matched first actual input, response and action")
        p["http"]=True
    for p in persons.values():
        visible=bool(p["receipt"])
        same((p["decision"] is not None,p["channel"],p["http"]),(visible,visible,visible),"Complete post-obstacle receipt, action and model evidence")
    return persons


def model_choice_table(root,cases,contracts,arms,scope,destination=None):
    persons=first_choice_records(root,cases,contracts,arms)
    totals=defaultdict(Counter); contributing=defaultdict(set); categories=defaultdict(Counter)
    group_models=defaultdict(set);group_teams=defaultdict(set)
    for (arm,case,_),p in persons.items():
        for grouping,level in groupings(p["composition"]):
            group=arm,grouping,level
            k=(*group,p["model"],p["role"])
            group_models[group].add(p["model"])
            group_teams[group].add(case)
            contributing[k].add(case)
            totals[k]["seats"]+=1
            d=p["decision"]
            if d is None:continue
            totals[k]["visible"]+=1
            for cat in p["menu"]:categories[k,cat]["eligible"]+=1
            selected=categories[k,d["category"]]
            selected["selected"]+=1
            selected["accepted"]+=d["state"]=="accepted"
    result=[];marginals=defaultdict(Counter)
    for group,models in sorted(group_models.items()):
        arm,grouping,level=group
        for model in sorted(models):
            for role in PERSON:
                k=(*group,model,role)
                seats,visible=totals[k]["seats"],totals[k]["visible"]
                same(sum(categories[k,cat]["selected"] for cat in CHANNELS),visible,"Each visible seat has exactly one first outcome")
                if grouping in ("composition","overall"):
                    marginals[arm,level,role]["seats"]+=seats
                    marginals[arm,level,role]["visible"]+=visible
                for cat in CHANNELS:
                    cc=categories[k,cat]
                    eligible=cc["eligible"] if cat in MENU_CATEGORIES else None
                    selected,accepted=cc["selected"],cc["accepted"]
                    check(0<=accepted<=selected<=visible<=seats and (eligible is None or selected<=eligible<=visible),
                          "Observed and menu-eligible seat denominators")
                    if grouping in ("composition","overall"):marginals[arm,level,role,cat].update(cc)
                    result.append(dict(arm=arm,grouping=grouping,composition=level,seat_model=model,role_group=role,category=cat,
                                teams_in_group=len(group_teams[group]),teams_with_observed_seats=len(contributing[k]),
                                observed_seats=seats,visible_first_step_seats=visible,menu_eligible_seats=eligible,
                                selected_seats=selected,accepted_seats=accepted,
                                selected_per_visible=selected/visible if visible else None,
                                selected_per_menu_eligible=selected/eligible if eligible else None,
                                accepted_per_menu_eligible=accepted/eligible if eligible else None))
    for r in records(root,"by_role.csv"):
        v=marginals[r["arm"],r["composition"],r["role_group"]]
        same((v["seats"],v["visible"]),(int(r["seats"]),int(r["blocked_seats"])),"Seat-model totals vs role totals")
    for r in records(root,"channel_choices.csv"):
        if r["receipt_window"]!="first_visible_receipt" or r["horizon"]!="1":continue
        k=(r["arm"],r["composition"],r["role_group"])
        cc=marginals[(*k,r["category"])]
        same((cc["selected"],cc["accepted"],marginals[k]["visible"]),(int(r["selected_slots"]),int(r["accepted_slots"]),int(r["available_decision_slots"])),
             "Seat-model choices vs registered composition/role marginal")
        if r["category"] in MENU_CATEGORIES:same(cc["eligible"],int(r["menu_eligible_slots"]),"Actual permission opportunities vs registered marginal")
    if scope=="formal":
        for arm in arms:
            for model in FORMAL_MODELS:
                for size,(owner,all_roles) in enumerate(((24,768),(36,1152),(24,768),(6,192)),1):
                    block=[k for k in totals if k[0]==arm and k[1]=="composition" and len(k[2].split("+"))==size and k[3]==model]
                    same((sum(totals[k]["seats"] for k in block if k[-1]=="owner"),sum(totals[k]["seats"] for k in block)),
                         (owner,all_roles),"Formal native seat assignment by number of model families")
                same(totals[arm,"network_type","mixed",model,"owner"]["seats"],66,"Formal mixed-team B denominator")
                same(totals[arm,"overall","ALL",model,"owner"]["seats"],90,"Formal all-team B denominator")
    write_csv(destination or root/FILE,result)
    return result
