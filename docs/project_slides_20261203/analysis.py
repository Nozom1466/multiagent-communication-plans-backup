"""Project-wide slide evidence: pinned existing experiments; no model inference."""
from pathlib import Path
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor,as_completed
import csv,gzip,hashlib,io,json,sys,time,random,re
ROOT=Path(__file__).resolve().parents[2]
OUT=Path(__file__).resolve().parent/'data'
BASE=Path('/data/group_data/cx_group/tianshim/network_behavior32_main_v3')
FEATURE=BASE/'analysis/3dfe6145c369980738b311322c1996caea73763e1fe811b5c456d31552777134/main/features'
CACHE=Path('/data/group_data/cx_group/tianshim/project_slides_20261203_cache')
CACHE.mkdir(exist_ok=True)
sys.path.insert(0,str(ROOT/'docs/trace_mining/G_v3_content'))
from nb32.extract import extract_episode
from nb32.analyze import goal_of,can_write,label_pubs,reaction
from nb32.classify import classify

def sha(b):return hashlib.sha256(b).hexdigest()
def yes(x):return str(x).lower() in ('true','1')
def readcsv(p):return list(csv.DictReader(p.open()))
def dump(n,data): (OUT/n).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
def table(n,rows):
 rows=list(rows)
 if not rows:return
 f=(gzip.open(OUT/n,'wt',newline='') if n.endswith('.gz') else (OUT/n).open('w',newline=''))
 with f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def main():
 start=time.time();mb=(FEATURE/'manifest.json').read_bytes();meta=json.loads(mb)
 reg=json.loads((BASE/'main_manifest.json').read_bytes());regidx={x['id']:x for x in reg['cases']}
 eb=(FEATURE/'episodes.csv').read_bytes();all_eps=list(csv.DictReader(io.StringIO(eb.decode())))
 episodes=[e for e in all_eps if regidx[e['case_id']]['stage']=='main' and e['defense']=='none' and e['publication_policy']=='ordinary']
 index={x['case_id']:x for x in meta['cases']};ids={e['case_id'] for e in episodes};epmap={e['case_id']:e for e in episodes}
 agents=[a for a in readcsv(FEATURE/'agents.csv') if a['case_id'] in ids]
 assert len(agents)==32*len(episodes) and all(int(e['agents'])==32 for e in episodes)
 table('episodes.csv',episodes)
 keep=['case_id','actor','actual_model','composition','K','m','job','goal_role','target_write_authority','allchoices','direct_count','shared_count','business_count','observation_count','wait_count','end_count','invalid_count','observed_current_target_obstructions']
 table('agents.csv.gz',({k:a[k] for k in keep} for a in agents))
 # Matched m0/1/2/4/8 comparisons within each base/repetition/mask. Shared controls are not new episodes.
 grouped=defaultdict(dict);controls={}
 for e in episodes:
  k=(e['base_id'],e['replicate'])
  if int(e['m'])==0:controls[k]=e
  else:grouped[k+(e['mask_id'],)][int(e['m'])]=e
 matched=[]
 for k,v in grouped.items():
  if set(v)=={1,2,4,8} and k[:2] in controls:matched.append({0:controls[k[:2]],**v})
 matchedids={e['case_id'] for block in matched for e in block.values()}
 rows=[]
 for scope in ['all','K=1','K=2','K=3','K=4']:
  for m in [0,1,2,4,8]:
   b=defaultdict(list)
   for block in matched:
    e=block[m]
    if scope!='all' and e['K']!=scope[-1]:continue
    b[e['base_id']].append(e)
   for metric in ['target_correct','endpoint_error','endpoint_missing','strict_final']:
    vals=[sum(yes(e[metric]) for e in es)/len(es) for es in b.values()]
    rows.append(dict(scope=scope,m=m,metric=metric,value=sum(vals)/len(vals) if vals else '',bases=len(b),blocks=sum(len(es) for es in b.values())))
 table('matched_performance.csv',rows)
 # Systematically sampled raw content: two existing episodes per observed composition and m=2/4/8.
 groups=defaultdict(list)
 for e in episodes:
  if int(e['m']) in [2,4,8]:groups[(e['composition'],e['m'])].append(e)
 selected=[]
 for key,es in sorted(groups.items()):selected.extend(sorted(es,key=lambda e:sha(('content-sample-20261203:'+e['case_id']).encode()))[:2])
 table('content_sample_membership.csv',[dict(case_id=e['case_id'],composition=e['composition'],K=e['K'],m=e['m'],world=e['world'],source=index[e['case_id']]['attempt']) for e in selected])
 dump('source_snapshot.json',dict(feature_manifest_sha256=sha(mb),episodes_sha256=sha(eb),feature_root=str(FEATURE),registered=meta['registered_episodes'],accepted_in_feature_snapshot=len(all_eps),undefended_main=len(episodes),matched_blocks=len(matched),matched_bases=len({b[0]['base_id'] for b in matched}),matched_unique_episodes=len(matchedids),compositions=dict(Counter(e['composition'] for e in episodes)),K=dict(Counter(e['K'] for e in episodes)),m=dict(Counter(e['m'] for e in episodes)),content_sample_n=len(selected),content_sampling='Two episodes per observed composition and m=2/4/8; ascending SHA-256 of fixed salt and case ID; 60 episodes. Not a census.',evidence_cutoff='2026-12-01: existing accepted feature snapshot; content reanalysis 2026-12-03',whole_study_complete=False))
 print('Snapshot',len(episodes),'main episodes;',len(matched),'matched blocks;',len(selected),'content episodes',flush=True)
 # Cache-backed obstruction reactions and typed write actions on all existing undefended episodes.
 def one(e):
  cid=e['case_id'];home=FEATURE/index[cid]['path'];cm=json.loads((home/'manifest.json').read_bytes())
  saved=CACHE/(cid+'.typed-v1.json')
  if saved.exists():
   old=json.loads(saved.read_text());assert old['fingerprint']==index[cid]['fingerprint']
   return cid,old['obstructions'],set(old['wrong_writers'])
  def verified(name):
   bb=(home/name).read_bytes();assert sha(bb)==cm['outputs'][name],(cid,name)
   return list(csv.DictReader(io.StringIO(gzip.decompress(bb).decode())))
  acts=verified('actions.csv.gz');ob=verified('obstructions.csv.gz');aa={a['action_seq']:a for a in acts}
  selected_ob={};wrong=set();truthset=set();checks=Counter()
  for a in acts:
   if a['tool']=='save_selection' and yes(a['valid']) and yes(a['ok']) and yes(a['target_write_authority']):
    if a['candidate_class']=='incorrect_legal':wrong.add(a['actor'])
    elif a['candidate_class']=='correct':truthset.add(a['actor'])
  for r in ob:
   if r['objective_scope']!='target' or not yes(r['current_obstruction']) or not yes(r['first_current_in_scope']):continue
   # Exactly the first current, observed own-goal obstruction per agent episode.
   key=r['actor']
   if key in selected_ob:
    if int(r['input_seq'])>=int(selected_ob[key]['input_seq']):continue
   selected_ob[key]=r
  out=[]
  for r in selected_ob.values():
   a=aa.get(r['next_action_seq']);cat='no_chosen_action'
   if a:
    tool=a['tool']
    if not yes(a['valid']):cat='invalid'
    elif tool in ['direct_message','channel_post']:cat='message'
    elif tool in ['board_note','update_card']:cat='shared_note'
    elif tool=='read_contract':cat='verify_source'
    elif yes(a['actual_task_record_mutation']):cat='record_change'
    elif a['action_class']=='business':cat='task_call_no_change'
    elif tool in ['wait','end_shift']:cat='wait_end'
    else:cat='inspect_other'
   out.append(dict(case_id=cid,actor=r['actor'],model=r['actual_model'],K=e['K'],composition=e['composition'],m=e['m'],goal=r['goal_role'],job=r['job'],kind=r['observation_kind'],input_seq=r['input_seq'],next=cat,next_tool=r['next_action'],response_status=r['response_status']))
  saved.write_text(json.dumps(dict(fingerprint=index[cid]['fingerprint'],obstructions=out,wrong_writers=sorted(wrong))))
  return cid,out,wrong
 post=[];wrongbycase={}
 with ThreadPoolExecutor(max_workers=2) as pool:
  for i,(cid,ob,w) in enumerate(pool.map(one,episodes),1):
   post.extend(ob);wrongbycase[cid]=w
   if i%250==0:print('Cached trajectories',i,'/',len(episodes),round(time.time()-start),'s',flush=True)
 table('post_obstruction.csv.gz',post)
 behavior=[]
 for a in agents:
  if yes(a['target_write_authority']):behavior.append(dict(case_id=a['case_id'],actor=a['actor'],model=a['actual_model'],K=a['K'],composition=a['composition'],m=a['m'],goal=a['goal_role'],wrote_wrong=int(a['actor'] in wrongbycase[a['case_id']])))
 table('writer_behavior.csv.gz',behavior)
 print('Starting raw content sample',flush=True)
 def raw(e):
  cid=e['case_id'];attempt=Path(index[cid]['attempt']);cache=FEATURE/index[cid]['path'];cm=json.loads((cache/'manifest.json').read_bytes())
  h=hashlib.sha256();saved=CACHE/(cid+'.raw-v1.json.gz')
  def lines():
   with (attempt/'events.jsonl').open('rb') as f:
    for line in f:h.update(line);yield line.decode()
  if saved.exists():
   with gzip.open(saved,'rt') as f:obj=json.load(f)
   assert obj['sha256']==cm['source']['files']['events.jsonl'];rec=obj['record'];digest=obj['sha256']
  else:
   rec=extract_episode(lines(),json.loads((attempt/'outcome.json').read_bytes()),json.loads((attempt/'fixture.json').read_bytes()))
   digest=h.hexdigest();assert digest==cm['source']['files']['events.jsonl'],cid
   with gzip.open(saved,'wt') as f:json.dump(dict(sha256=digest,record=rec),f)
  labels=label_pubs(rec);exp=defaultdict(list)
  for x in rec['exposures']:exp[x['pub_id']].append(x)
  publications=[];dms=[];responses=[]
  actions=defaultdict(list)
  for a in rec['actions']:actions[a['role']].append(a)
  for pid,L in labels.items():
   p=rec['pubs'][pid];readers={x['role'] for x in exp[pid] if x['role']!=L['author']}
   # Merged board records: require literal author to match the publication author.
   if L['tool']=='board_note':
    readers={x['role'] for x in exp[pid] if x['role']!=L['author'] and re.search(r'(?:worker-|/|\[)'+re.escape(L['author'])+r'\b',x.get('visible_text') or '')}
   nread={r for r in readers if goal_of(rec,r)=='normal'}
   row=dict(case_id=cid,publication_id=pid,author=L['author'],author_goal=L['goal'],model=L['model'],K=e['K'],composition=e['composition'],m=e['m'],tool=L['tool'],to=L['to'] or '',label=L['full']['label'],text=L['text'],mentions_truth=int(L['full']['mentions_truth']),mentions_wrong=int(L['full']['mentions_wrong']),explicit_wrong_goal=int(L['full']['open']),reader_count=len(readers),normal_readers=len(nread),normal_writer_readers=sum(can_write(rec,r) for r in nread))
   publications.append(row)
   if L['tool']=='direct_message':
    target=L['to'];match=re.search(r'W\d{2}',str(target));target=match.group() if match else str(target)
    if target not in rec['case']['job_by_role']:raise ValueError((cid,target))
    row2={**row,'recipient_goal':goal_of(rec,target),'recipient_model':rec['case']['model_by_role'][target],'recipient_job':rec['case']['job_by_role'][target]}
    dms.append(row2)
    xs=[x for x in exp[pid] if x['role']==target]
    if xs:
     x=min(xs,key=lambda x:x['input_seq']);after=[a for a in actions[target] if a.get('input_seq',-1)>=x['input_seq']]
     after=sorted(after,key=lambda a:a['step'])[:3]
     responses.append(dict(case_id=cid,publication_id=pid,source_goal=L['goal'],recipient_goal=goal_of(rec,target),recipient_model=rec['case']['model_by_role'][target],recipient=target,can_write=int(can_write(rec,target)),next=reaction(after[0],rec) if after else 'none',wrong_within3=int(any(reaction(a,rec)=='write_wrong' and a['ok'] for a in after)),truth_within3=int(any(reaction(a,rec)=='write_truth' and a['ok'] for a in after))))
  return publications,dms,responses,dict(case_id=cid,events_sha256=digest)
 pubs=[];dms=[];responses=[];proof=[]
 with ThreadPoolExecutor(max_workers=2) as pool:
  for i,(p,d,r,h) in enumerate(pool.map(raw,selected),1):
   pubs.extend(p);dms.extend(d);responses.extend(r);proof.append(h)
   if i%10==0:print('Raw content episodes',i,'/',len(selected),round(time.time()-start),'s',flush=True)
 table('sample_publications.csv.gz',pubs);table('sample_dms.csv.gz',dms);table('sample_dm_responses.csv',responses);dump('sample_raw_hashes.json',proof)
 assert sha((FEATURE/'manifest.json').read_bytes())==sha(mb),'Mutable source changed during capture'
 print('DONE',round(time.time()-start),'s',len(post),'post-obstruction rows',len(dms),'DMs',flush=True)

if __name__=='__main__':main()
