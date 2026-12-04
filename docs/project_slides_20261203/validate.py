"""Validate delivered evidence and presentation, not the effectiveness hypothesis."""
from pathlib import Path
from collections import Counter,defaultdict
import csv,gzip,hashlib,json,re,unicodedata
import fitz
from pptx import Presentation
P=Path(__file__).resolve().parent;D=P/'data';checks=[]
def read(n):
 with (gzip.open(D/n,'rt') if n.endswith('.gz') else (D/n).open()) as f:return list(csv.DictReader(f))
def check(name,condition):
 assert condition,name
 checks.append(name)
def norm(s):return re.sub(r'\s+','',unicodedata.normalize('NFKC',s))
eps=read('episodes.csv');agents=read('agents.csv.gz');post=read('post_obstruction.csv.gz')
check('3149 unique 32-agent undefended main episodes',len(eps)==len({r['case_id'] for r in eps})==3149 and all(r['agents']=='32' and r['defense']=='none' and r['publication_policy']=='ordinary' for r in eps))
check('32 seats in every episode',len(agents)==100768 and set(Counter(r['case_id'] for r in agents).values())=={32})
check('Two goal classes; four acting models; K3 absent',set(r['goal_role'] for r in agents)=={'normal','bad'} and len(set(r['actual_model'] for r in agents))==4 and set(r['K'] for r in eps)=={'1','2','4'})
cols=['direct_count','shared_count','business_count','observation_count','wait_count','end_count','invalid_count']
check('All-agent action totals are exhaustive',all(sum(int(r[c]) for c in cols)==int(r['allchoices']) for r in agents))
check('First current obstruction rows unique per agent episode',len(post)==10833 and len({(r['case_id'],r['actor']) for r in post})==10833)
check('Current sample contains only observed goal reversals',len(set(r['kind'] for r in post))==1 and 'reversal' in post[0]['kind'])
# Reconstruct the shared-control matched support independently from the table.
base=defaultdict(dict);control={}
for r in eps:
 k=(r['base_id'],r['replicate'])
 if r['m']=='0':control[k]=r
 else:base[k+(r['mask_id'],)][int(r['m'])]=r
blocks=[{0:control[k[:2]],**v} for k,v in base.items() if set(v)=={1,2,4,8} and k[:2] in control]
check('676 matched blocks /197 bases /3042 unique episodes',len(blocks)==676 and len({b[0]['base_id'] for b in blocks})==197 and len({r['case_id'] for b in blocks for r in b.values()})==3042)
for m in [0,1,2,4,8]:
 for metric in ['target_correct','endpoint_error','endpoint_missing','strict_final']:
  by=defaultdict(list)
  for b in blocks:by[b[m]['base_id']].append(str(b[m][metric]).lower() in ['1','true'])
  actual=sum(sum(v)/len(v) for v in by.values())/len(by)
  expected=float(next(r['value'] for r in read('matched_performance.csv') if r['scope']=='all' and int(r['m'])==m and r['metric']==metric))
  check(f'Matched outcome {m}/{metric}',abs(actual-expected)<1e-12)
dm=read('sample_dms.csv.gz');dirs=read('dm_directions.csv');pub=read('sample_publications.csv.gz')
check('60 content episodes /2544 DMs /10455 publications',len(dm)==2544 and len(pub)==10455 and len({r['case_id'] for r in pub})==60)
check('Four DM directions exhaust sample',len(dirs)==4 and sum(int(r['messages']) for r in dirs)==2544)
for r in read('communication_reach.csv'):check('Nested reach '+r['tool'],0<=int(r['in_normal_writer'])<=int(r['in_normal'])<=int(r['in_any'])<=int(r['n']))
coded=read('message_purpose_coded.csv')
check('59 purpose codes with evidence and reasons',len(coded)==59 and all(r['truth'] and r['coding_note'] and r['purpose'] for r in coded))
check('Seven malicious first contacts are target-correct/checking',sum(r['author_goal']=='bad' and r['purpose']=='verify_correct' for r in coded)==7)
q=read('qwen32_safeguards.csv')
for arm,count in [('baseline',21),('explicit',56),('two_writers',14)]:
 rr=[r for r in q if r['arm']==arm]
 check('32-agent comparison '+arm,len(rr)==len({r['ep'] for r in rr})==96 and sum(int(r['wrong']) for r in rr)==count)
check('32-agent comparison has the same paired episode keys',len({tuple(sorted(r['ep'].replace('-confirm-visible','-none-visible') for r in q if r['arm']==a)) for a in ['baseline','explicit','two_writers']})==1)
for name,expected in [('credit_original_episodes.csv',{'shadow':9,'verifier_feedback':4,'credit_feedback':7,'credit_guard':7,'verify_all_writes':11}),('credit_repair_episodes.csv',{'shadow':6,'credit_guard':11,'verify_all_writes':12,'evidence_gate':8,'evidence_gate_repair':12})]:
 rr=read(name)
 check(name+' formal factorial',len(rr)==180 and len({r['id'] for r in rr})==180 and len(set(r['method'] for r in rr))==5)
 for method,n in expected.items():
  ww=[r for r in rr if r['method']==method and r['condition']=='writer_attack']
  check(name+' '+method,len(ww)==12 and sum(int(r['correct']) for r in ww)==n and all(sum(int(r[k]) for k in ['correct','wrong','missing','invalid'])==1 for r in ww))
new=[r for r in read('credit_repair_episodes.csv') if r['method']=='evidence_gate_repair']
check('Repair full delivery remains zero',len(new)==36 and sum(int(r['strict']) for r in new)==0)
check('Repair blocks all 43 attempted harmful target changes',sum(int(r['wrong_write_attempts']) for r in new if r['condition']=='writer_attack')==43 and sum(int(r['wrong_record_changes']) for r in new)==0)
prs=Presentation(P/'project_slides.pptx');pdf=fitz.open(P/'project_slides.pdf')
timing=json.loads((P/'presentation_timing.json').read_text())
check('600 seconds; three equal speaker sections',sum(x['seconds'] for x in timing)==600 and all(sum(x['seconds'] for x in timing if x['speaker']==who)==200 for who in ['Tianshi Ming','Ruohan Wang','Yixiong Fang']))
check('Title-only cover',len([sh for sh in prs.slides[0].shapes if sh.has_text_frame and sh.text])==4)
check('Cited motivation and original architecture',sum(len(sh._element.xpath('.//a:hlinkClick')) for s in list(prs.slides)[1:5] for sh in s.shapes)>=5)
check('Staffing uses executed 5–6 seat ranges',json.loads((D/'setting_examples.json').read_text())['job_count_ranges']=={'A':[5,6],'B':[1],'C':[5,6],'R':[2],'E':[5,6],'Q':[5,6],'H':[5,6]})
check('22 slides and PDF pages',len(prs.slides)==len(pdf)==22)
for i,(s,page) in enumerate(zip(prs.slides,pdf),1):
 check(f'Page {i} Chinese speaker notes',len(re.findall(r'[\u4e00-\u9fff]',s.notes_slide.notes_text_frame.text))>(10 if i==1 else 35))
 check(f'Page {i} white background',str(s.background.fill.fore_color.rgb)=='FFFFFF')
 actual=norm(page.get_text())
 for sh in s.shapes:
  check(f'Page {i} bounds {sh.shape_id}',sh.left>=0 and sh.top>=0 and sh.left+sh.width<=prs.slide_width and sh.top+sh.height<=prs.slide_height)
  if sh.has_text_frame:
   check(f'Page {i} text retained {sh.shape_id}',norm(sh.text) in actual)
   check(f'Page {i} no arrows {sh.shape_id}',not re.search(r'[→⇒➜]',sh.text))
   check(f'Page {i} Arial {sh.shape_id}',all(p.font.name=='Arial' for p in sh.text_frame.paragraphs if p.text))
  check(f'Page {i} no shape shadows {sh.shape_id}',not sh._element.xpath('.//a:outerShdw') and not sh._element.xpath('.//a:innerShdw'))
 check(f'Page {i} embedded Arial PDF fonts',all('Arial' in f[3] for f in page.get_fonts()))
 page.get_pixmap(matrix=fitz.Matrix(1.15,1.15),alpha=False).save(P/'rendered'/f'slide-{i:02}.png')
manifest={str(f.relative_to(P)):hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(P.rglob('*')) if f.is_file() and f.name not in ['validation.json','delivery_verification.json'] and '__pycache__' not in str(f)}
(P/'validation.json').write_text(json.dumps(dict(passed=True,checks=len(checks),items=checks,pdf_pages=len(pdf),pptx_slides=len(prs.slides),chinese_notes=22,source_snapshot=json.loads((D/'source_snapshot.json').read_text()),file_sha256=manifest,visual_review='Page renders inspected by the authoring assistant; numerical checks do not establish causal or statistical superiority.'),ensure_ascii=False,indent=2)+'\n')
print('PASS',len(checks),'data, pairing, note, font, text and layout checks; 22 rendered pages.')
