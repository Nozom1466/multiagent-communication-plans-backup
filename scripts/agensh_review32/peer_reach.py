"""Within-team count of distinct seats that received at least one identifiable peer publication."""
from collections import Counter, defaultdict
import json

from acceptance import check, same

ROUTES=("dm","channel","board","card")


class PeerReach:
    """Cross-check actual input observations against native publication and network-edge ledgers."""
    def __init__(self,seats):
        self.seats=set(seats)
        same(len(self.seats),32,"Native reach denominator")
        self.publications=defaultdict(set)
        self.encounters=defaultdict(set)
        self.by_publication=defaultdict(set)
        self.edge_readers=defaultdict(set)
        self.edge_counts=Counter()
        self.first_inputs={}
        self.ambiguous=Counter()
        self.board_readers={"snapshot":set(),"requested":set()}

    def observe(self,table,row):
        route=row.get("route")
        if table=="network_posts":
            self.publications[route].add(row["post"])
        elif table=="network_publications":
            pub=int(row["publication_seq"])
            self.publications[route].add(pub)
            readers=json.loads(row["confirmed_peer_readers"])
            check(row["sender"] not in readers,"Public artifact attributed to its own reader")
            self.by_publication[route].update((pub,reader) for reader in readers)
        elif table=="network_audience" and row["status"]=="presented" and row["sender"]!=row["recipient"]:
            self.record(route,row["post"],row["recipient"],row["first_presented_seq"])
        elif table=="network_reads" and row["relation"]=="peer":
            if row["source_status"]=="ambiguous":
                self.ambiguous[route]+=1
            elif row["source_status"]=="unique":
                candidates=json.loads(row["candidate_publication_seqs"])
                same(len(candidates),1,"Unique public artifact source")
                check(row["rendered_author"]!=row["actor"],"Peer artifact must be by another seat")
                self.record(route,int(candidates[0]),row["actor"],row["input_seq"])
                if route=="board":
                    mode=row["mode"]
                    check(mode in self.board_readers,"Unknown mode for uniquely attributed board input")
                    if mode=="requested":
                        same(int(row["input_step"]),int(row["read_action_step"])+1,"Board read receipt in next own input")
                    self.board_readers[mode].add(row["actor"])
        elif table=="network_edges" and int(row["self_edge"])==0:
            count=int(row["presented"] if route in ("dm","channel") else row["unique_confirmed_publications"])
            if count:
                self.edge_counts[route]+=count
                self.edge_readers[route].add(row["recipient"])

    def record(self,route,pub,reader,input_seq):
        check(reader in self.seats and input_seq not in (None,"") and int(input_seq)>0,
              "Peer publication requires an actual recipient input")
        self.encounters[route].add((pub,reader))
        key=(route,reader)
        self.first_inputs[key]=min(int(input_seq),self.first_inputs.get(key,int(input_seq)))

    def rows(self,header):
        for route in ROUTES:
            pairs=self.encounters[route]
            recipients={reader for _,reader in pairs}
            check(all(pub in self.publications[route] for pub,_ in pairs),"Observed input has no native publication")
            if route in ("board","card"):
                same(pairs,self.by_publication[route],"Input observations and public artifact reader identities")
            same(recipients,self.edge_readers[route],"Distinct native peer recipients")
            same(len(pairs),self.edge_counts[route],"Confirmed publication-to-recipient encounters")
            readers=sorted(recipients)
            categories=("snapshot_only","requested_only","both_modes")
            split={f"board_{name}_recipients":None for name in categories}
            split["board_recipient_ids_by_mode"]=None
            if route=="board":
                automatic=self.board_readers["snapshot"]
                requested=self.board_readers["requested"]
                members={"snapshot_only":automatic-requested,"requested_only":requested-automatic,
                         "both_modes":automatic & requested}
                same(automatic | requested,recipients,"All reached board peers have an evidenced observation mode")
                same(sum(len(v) for v in members.values()),len(readers),"Exclusive board observation-mode partition")
                split.update({f"board_{name}_recipients":len(ids) for name,ids in members.items()})
                split["board_recipient_ids_by_mode"]=json.dumps({k:sorted(v) for k,v in members.items()},separators=(",",":"))
            yield dict(**header,route=route,team_seats=len(self.seats),publications=len(self.publications[route]),
                       confirmed_publication_recipient_pairs=len(pairs),confirmed_unique_peer_recipients=len(readers),
                       recipient_ids=json.dumps(readers,separators=(",",":")),
                       first_confirmed_input_seq_by_recipient=json.dumps({r:self.first_inputs[route,r] for r in readers},separators=(",",":")),
                       ambiguous_peer_view_records_excluded=self.ambiguous[route],**split)
