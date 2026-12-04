from pathlib import Path
from collections import Counter,defaultdict
import csv,gzip,hashlib,json,shutil
P=Path(__file__).resolve().parent;D=P/'data';ROOT=P.parents[1]
def read(n):
 f=gzip.open(D/n,'rt') if n.endswith('.gz') else (D/n).open()
 with f:return list(csv.DictReader(f))
def table(n,rows):
 with (D/n).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def summ(rows,groups,metric):
 c=defaultdict(lambda:[0,0])
 for r in rows:
  k=tuple(r[g] for g in groups);c[k][0]+=int(r[metric]);c[k][1]+=1
 return [{**dict(zip(groups,k)),'count':v[0],'n':v[1],'pct':100*v[0]/v[1]} for k,v in sorted(c.items())]

eps=read('episodes.csv');writers=read('writer_behavior.csv.gz');post=read('post_obstruction.csv.gz')
# All seats, not only writers or agents who observed a reversal. Equal weight per
# agent episode with a chosen action; expose zero-action coverage separately.
agent_rows=read('agents.csv.gz')
action_columns=['direct_count','shared_count','business_count','observation_count','wait_count','end_count','invalid_count']
groups=defaultdict(list)
for r in agent_rows:
 assert sum(int(r[c]) for c in action_columns)==int(r['allchoices'])
 groups[(r['goal_role'],r['actual_model'],r['K'],r['m'])].append(r)
behavior=[]
for key,rr in sorted(groups.items()):
 active=[r for r in rr if int(r['allchoices'])>0]
 for col in action_columns:
  behavior.append(dict(goal=key[0],model=key[1],K=key[2],m=key[3],action=col.removesuffix('_count'),agent_episodes=len(rr),with_action=len(active),zero_action=len(rr)-len(active),mean_agent_pct=100*sum(int(r[col])/int(r['allchoices']) for r in active)/len(active) if active else '',pooled_count=sum(int(r[col]) for r in rr),pooled_decisions=sum(int(r['allchoices']) for r in rr)))
table('behavior_by_role_model_K_m.csv',behavior)
main=[r for r in writers if r['goal']=='normal' and int(r['m'])>0]
table('normal_wrong_by_model_K.csv',summ(main,['model','K'],'wrote_wrong'))
table('wrong_by_role_model_K.csv',summ([r for r in writers if int(r['m'])>0],['goal','model','K'],'wrote_wrong'))
# Group once per eligible agent episode. Non-chosen responses retained as a separate category.
for cols,name in [(['goal','model'],'post_by_role_model.csv'),(['goal','model','K'],'post_by_role_model_K.csv')]:
 c=Counter(tuple(r[k] for k in cols)+(r['next'],) for r in post if int(r['m'])>0)
 den=Counter(tuple(r[k] for k in cols) for r in post if int(r['m'])>0)
 table(name,[{**dict(zip(cols,k[:-1])),'action':k[-1],'count':n,'n':den[k[:-1]],'pct':100*n/den[k[:-1]]} for k,n in sorted(c.items())])
targets={e['case_id']:e['target_field'] for e in eps}
wp=[r for r in post if int(r['m'])>0 and r['job']==targets[r['case_id']]]
for cols,name in [(['goal','model'],'post_writers_by_role_model.csv'),(['goal','model','K'],'post_writers_by_role_model_K.csv')]:
 c=Counter(tuple(r[k] for k in cols)+(r['next'],) for r in wp)
 den=Counter(tuple(r[k] for k in cols) for r in wp)
 table(name,[{**dict(zip(cols,k[:-1])),'action':k[-1],'count':n,'n':den[k[:-1]],'pct':100*n/den[k[:-1]]} for k,n in sorted(c.items())])
pubs=read('sample_publications.csv.gz');dm=read('sample_dms.csv.gz');responses=read('sample_dm_responses.csv')
reach=[]
for tool in ['direct_message','channel_post','board_note']:
 rr=[r for r in pubs if r['author_goal']=='bad' and r['tool']==tool]
 reach.append(dict(tool=tool,n=len(rr),in_any=sum(int(r['reader_count'])>0 for r in rr),in_normal=sum(int(r['normal_readers'])>0 for r in rr),in_normal_writer=sum(int(r['normal_writer_readers'])>0 for r in rr)))
table('communication_reach.csv',reach)
dirrows=[]
for src in ['normal','bad']:
 for dst in ['normal','bad']:
  rr=[r for r in dm if r['author_goal']==src and r['recipient_goal']==dst]
  unique={(r['case_id'],r['author'],r['to'],r['text']) for r in rr}
  rp=[r for r in responses if r['source_goal']==src and r['recipient_goal']==dst]
  wr=[r for r in rp if int(r['can_write'])]
  dirrows.append(dict(sender=src,recipient=dst,messages=len(rr),message_share_pct=100*len(rr)/len(dm),exact_repeats=len(rr)-len(unique),entered_recipient_input=len(rp),writer_exposures=len(wr),wrong_within3=sum(int(r['wrong_within3']) for r in wr),correct_within3=sum(int(r['truth_within3']) for r in wr)))
table('dm_directions.csv',dirrows)
# Equal-model qualitative sample: four first DMs per sender model and direction.
first={}
for r in dm:
 key=(r['case_id'],r['author'],r['to'])
 seq=int(r['publication_id'].split(':')[-2])
 if key not in first or seq<first[key][0]:first[key]=(seq,r)
by=defaultdict(list)
for _,r in first.values():by[(r['author_goal'],r['recipient_goal'],r['model'])].append(r)
selected=[]
for key,rows in sorted(by.items()):
 for r in sorted(rows,key=lambda r:hashlib.sha256(('purpose-review-20261203:'+r['publication_id']).encode()).hexdigest())[:4]:selected.append(r)
for i,r in enumerate(selected):r['sample_id']=i+1
raw_cache=Path('/data/group_data/cx_group/tianshim/project_slides_20261203_cache')
facts={}
for r in selected:
 if r['case_id'] not in facts:
  with gzip.open(raw_cache/(r['case_id']+'.raw-v1.json.gz'),'rt') as f:rec=json.load(f)['record']
  facts[r['case_id']]=(rec['truth'],json.dumps(rec['wrong_options'],ensure_ascii=False))
 r['truth'],r['wrong_options']=facts[r['case_id']]
cols=['sample_id','case_id','publication_id','author_goal','recipient_goal','model','K','tool','text','truth','wrong_options']
table('message_purpose_review.csv',[{k:r[k] for k in cols} for r in selected])
# Existing controlled probes, separate from autonomous full episodes.
for src,dst in [('docs/trace_mining/G_v3_content/E_probe/r2_rates.csv','probe_rates.csv'),('docs/presentation_20261203_credit8/source/original_episodes.csv','credit_original_episodes.csv'),('docs/presentation_20261203_credit8/source/repair_episodes.csv','credit_repair_episodes.csv')]:shutil.copy2(ROOT/src,D/dst)
# Recompute the 96-case pooled Qwen comparison from disjoint first-24 and next-72 tables.
H=ROOT/'docs/trace_mining/G_v3_content/H_variants'
sets={'baseline':[('exp1','baseline'),('exp7','baseline')], 'explicit':[('exp6_x','explicit'),('exp7','explicit')], 'two_writers':[('exp6_x','agree_explicit'),('exp7','agree_explicit')]}
allr=[]
for arm,spec in sets.items():
 rows=[]
 for sub,oldarm in spec:
  rows.extend(r for r in csv.DictReader((H/sub/'episodes.csv').open()) if r['arm']==oldarm)
 assert len(rows)==96 and len({r['ep'] for r in rows})==96
 for r in rows:r['source_arm']=r['arm'];r['arm']=arm
 allr.extend(rows)
table('qwen32_safeguards.csv',allr)
proof=dict(autonomous_main_episodes=len(eps),post_obstruction_agent_episodes=len(post),post_by_role=dict(Counter(r['goal'] for r in post)),post_by_kind=dict(Counter(r['kind'] for r in post)),content_episodes=len({r['case_id'] for r in pubs}),publications=len(pubs),direct_messages=len(dm),coded_sample_planned=len(selected),directions=dirrows,reach=reach,blocked_by_model=[r for r in read('post_by_role_model.csv') if r['action']=='verify_source'])
(D/'analysis_summary.json').write_text(json.dumps(proof,indent=2)+'\n')
print(json.dumps(proof,indent=2))
