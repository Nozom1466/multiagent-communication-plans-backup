"""Descriptive cross-model DM addressing, conditional on the actual sender and target job."""
from collections import Counter, defaultdict
import csv
import gzip
import math
import random

# Every address pool contains 1 to 31 legal peers. Integer units preserve exact pooled expectations.
UNIT = math.lcm(*range(1,32))
METRICS = ("observed_cross_share", "uniform31_expected_cross_share", "target_job_expected_cross_share",
           "observed_minus_uniform31", "observed_minus_target_job", "target_job_minus_uniform31",
           "observed_minus_target_job_among_variable_pools")
COUNTS = ("messages","observed_cross","candidate_slots","cross_candidate_slots","only_one_eligible_peer",
          "one_model_in_pool","multi_peer_one_model_in_pool","always_same_model","always_cross_model",
          "variable_cross_opportunity","cross_observed_among_variable","multi_model_but_always_cross")
MESSAGES = ("case","world","seed","model_subset","post","send_receipt_seq","sender","sender_model","sender_job",
            "recipient","recipient_model","target_job","eligible_peers","eligible_cross_peers","distinct_candidate_models",
            "eligible_cross_peers_uniform31","observed_cross")


def estimate(cc):
    n=cc["messages"]
    if not n:
        return [None]*len(METRICS)
    actual=cc["observed_cross"]/n
    general=cc["uniform_units"]/(UNIT*n)
    conditional=cc["job_units"]/(UNIT*n)
    variable=cc["variable_cross_opportunity"]
    # All fixed-relation pools contribute exactly zero to the conditional residual.
    delta=(cc["observed_cross"]*UNIT-cc["job_units"])/UNIT
    return [actual,general,conditional,actual-general,delta/n,conditional-general,
            delta/variable if variable else None]


def result(cc):
    return dict(**{k:cc[k] for k in COUNTS},
                expected_cross_addresses_uniform31=cc["uniform_units"]/UNIT,
                expected_cross_addresses_target_job=cc["job_units"]/UNIT,
                **dict(zip(METRICS,estimate(cc))))


def emit_table(path, records, columns=None):
    iterator=iter(records)
    first=next(iterator,None)
    with (gzip.open(path,"wt",newline="") if path.suffix==".gz" else path.open("w",newline="")) as f:
        writer=csv.DictWriter(f,fieldnames=columns or list(first))
        writer.writeheader()
        if first is not None:
            writer.writerow(first);writer.writerows(iterator)


class DMOpportunity:
    def __init__(self, roster, jobs, subsets, worlds, seeds):
        self.roster=roster;self.jobs=jobs;self.subsets=subsets;self.worlds=worlds;self.seeds=seeds
        self.cases=defaultdict(Counter)
        self.role_pairs=defaultdict(Counter)
        self.posts=[];self.seen=set()

    def add(self,r):
        cid,sender,recipient=r["case"],r["sender"],r["intended_recipient"]
        roster=self.roster[cid]; jobs=self.jobs[cid]
        src,dst=roster[sender],roster[recipient]
        sj,tj=jobs[sender],jobs[recipient]
        if r["sender_job"]!=sj or r["sender_model"]!=src or sender==recipient:
            raise ValueError("DM sender role, recipient or model attribution mismatch")
        identity=cid,r["post"]
        if identity in self.seen:raise ValueError("Duplicate accepted native DM")
        self.seen.add(identity)
        peers=[m for actor,m in roster.items() if actor!=sender and jobs[actor]==tj]
        k=len(peers);other=sum(m!=src for m in peers);n_models=len(set(peers))
        all_other=sum(m!=src for m in roster.values())
        if len(roster)!=32 or not k or k>31 or dst not in peers:
            raise ValueError("Empty or invalid target-role opportunity")
        cross=int(src!=dst)
        if (not other and cross) or (k==other and not cross):raise ValueError("Impossible target-model relation")
        choice=0<other<k
        cc=dict(messages=1,observed_cross=cross,candidate_slots=k,cross_candidate_slots=other,
                only_one_eligible_peer=int(k==1),one_model_in_pool=int(n_models==1),
                multi_peer_one_model_in_pool=int(k>1 and n_models==1),
                always_same_model=int(other==0),always_cross_model=int(other==k),
                variable_cross_opportunity=int(choice),cross_observed_among_variable=int(choice and cross),
                multi_model_but_always_cross=int(n_models>1 and other==k),
                uniform_units=all_other*(UNIT//31),job_units=other*(UNIT//k))
        self.cases[cid].update(cc)
        self.role_pairs[self.subsets[cid],sj,tj].update(cc)
        self.posts.append(dict(zip(MESSAGES,(cid,self.worlds[cid],self.seeds[cid],self.subsets[cid],
            r["post"],int(r["send_receipt_seq"]),sender,src,sj,recipient,dst,tj,k,other,n_models,all_other,cross))))

    def verify_case(self,cid,original):
        cc=self.cases[cid]
        if (cc["messages"]!=original["cross"]["dm_addressed"]+original["same"]["dm_addressed"] or
            cc["observed_cross"]!=original["cross"]["dm_addressed"] or
            cc["uniform_units"]!=original["cross"]["publication_recipient_slots"]*(UNIT//31) or
            cc["messages"]!=cc["always_same_model"]+cc["always_cross_model"]+cc["variable_cross_opportunity"] or
            cc["one_model_in_pool"]!=cc["only_one_eligible_peer"]+cc["multi_peer_one_model_in_pool"]):
            raise ValueError("Role-conditioned DM totals disagree with original addresses or uniform31 slots")

    def write(self,out,resamples):
        case_rows=[];world_counts=defaultdict(Counter);ids=defaultdict(list)
        for cid,g in sorted(self.subsets.items()):
            cc=self.cases[cid]
            case_rows.append(dict(case=cid,world=self.worlds[cid],seed=self.seeds[cid],model_subset=g,**result(cc)))
            ids[g].append(cid);world_counts[g,self.worlds[cid]].update(cc)
        emit_table(out/"dm_target_job_messages.csv.gz",self.posts,MESSAGES)
        emit_table(out/"dm_target_job_cases.csv",case_rows)
        role_rows=[dict(model_subset=g,sender_job=s,target_job=t,**result(cc))
                   for (g,s,t),cc in sorted(self.role_pairs.items())]
        emit_table(out/"dm_target_job_pairs.csv",role_rows,["model_subset","sender_job","target_job",*result(Counter())])
        groups=[];intervals=[];cache={}
        for g,cids in sorted(ids.items()):
            worlds=tuple(sorted({self.worlds[i] for i in cids}))
            by_world=[world_counts[g,w] for w in worlds]
            total=sum(by_world,Counter())
            coverage=dict(episodes=len(cids),episodes_with_dm=sum(self.cases[c]["messages"]>0 for c in cids),
                          episodes_without_dm=sum(self.cases[c]["messages"]==0 for c in cids),
                          worlds=len(worlds),worlds_with_dm=sum(c["messages"]>0 for c in by_world),
                          worlds_with_variable_pools=sum(c["variable_cross_opportunity"]>0 for c in by_world))
            groups.append(dict(model_subset=g,**coverage,**result(total)))
            if worlds not in cache:
                rng=random.Random(651901)
                cache[worlds]=[tuple(rng.randrange(len(worlds)) for _ in worlds) for _ in range(resamples)]
            keys=("messages","observed_cross","uniform_units","job_units","variable_cross_opportunity")
            world_values=[tuple(c[k] for k in keys) for c in by_world]
            samples=[[] for _ in METRICS]
            for selected in cache[worlds]:
                pooled=dict(zip(keys,map(sum,zip(*(world_values[i] for i in selected)))))
                for b,point in zip(samples,estimate(pooled)):
                    if point is not None:b.append(point)
            for metric,b,point in zip(METRICS,samples,estimate(total)):
                b.sort()
                eligible_worlds=coverage["worlds_with_variable_pools"] if metric==METRICS[-1] else coverage["worlds_with_dm"]
                ci=bool(b and eligible_worlds>=2)
                intervals.append(dict(model_subset=g,metric=metric,estimate=point,
                    bootstrap_low=b[int(.025*len(b))] if ci else None,
                    bootstrap_high=b[min(int(.975*len(b)),len(b)-1)] if ci else None,
                    bootstrap_valid=len(b),bootstrap_requested=resamples,supporting_worlds=eligible_worlds,**coverage))
        emit_table(out/"dm_target_job_groups.csv",groups)
        emit_table(out/"dm_target_job_contrasts.csv",intervals)
        return dict(messages=len(self.posts),episodes=len(case_rows),zero_dm_episodes=sum(x["episodes_without_dm"] for x in groups),
            method="Within each accepted DM, hold the observed sender and the addressed native job fixed. The candidate pool includes every other seat with that job. The cross-model expectation for that DM is the count of candidates with a model different from the sender divided by the number of candidates. Average these individual fractions over accepted DMs. Candidate counts are not pooled into a single ratio.",
            denominators="Always-same, always-cross and variable pools partition accepted DMs; single-candidate pools are included in single-model pools. More than one candidate model can still force a cross-model DM when the sender model is absent. Message-free episodes remain in cluster and coverage counts, with undefined shares. Structural zero in an entirely forced group has no within-pool choice interpretation. The variable-pool residual is undefined without variable pools.",
            uncertainty="Draw whole worlds with replacement (seed 651901), retaining all their seeds and DMs. Matched compositions reuse the same vector of bootstrap worlds. Each replicate recomputes pooled fractions. Zero-message replicates are excluded from shares; zero-variable-pool replicates are excluded from the variable-pool residual. Limits require two supporting worlds.",
            interpretation="The reference conditions on the job actually chosen, which can itself depend on team composition or task state. It holds sender output frequency fixed and includes all legally addressable seats regardless of activity. Differences describe allocation of addresses within the observed pools and do not identify preference for a model. Addressing does not establish delivery or reading.")
