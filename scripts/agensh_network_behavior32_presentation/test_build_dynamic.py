"""Synthetic content/provenance regressions; no scientific run or scheduled refresh."""
import csv,importlib.util,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
S=importlib.util.spec_from_file_location('build_dynamic',Path(__file__).with_name('build_dynamic.py'));b=importlib.util.module_from_spec(S);S.loader.exec_module(b)
METHODS=('none','advice','fresh','confirm');METRICS=('endpoint_error','endpoint_missing','target_correct','strict_final','ever_delivered')
class DynamicTests(unittest.TestCase):
 def fixture(self,n=2,flip=False):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);p=Path(self.tmp.name);eps=[]
  for i in range(n):
   for m in(0,1):
    for method in METHODS:
     wrong=int(m==1 and (method=='confirm' if flip else method=='none'))
     eps.append(dict(case_id=f'c{i}-{m}-{method}',base_id=f'b{i}',replicate='0',m=str(m),defense=method,endpoint_error=wrong,endpoint_missing=0,target_correct=1-wrong,strict_final=0,ever_delivered=0))
  cohort=dict(joint_blocks=n,unique_bases=n,both_repetitions_complete_bases=0,unique_episodes=8*n,case_ids=sorted(e['case_id'] for e in eps),snapshot_cutoff_utc='2026-12-01T11:00:00+00:00')
  rows=[]
  for m in(0,1):
   for method in METHODS:
    rr=[e for e in eps if int(e['m'])==m and e['defense']==method]
    for metric in METRICS:
     count=sum(e[metric] for e in rr);rows.append(dict(scope='overall',scope_value='all',m=m,method=method,metric=metric,episodes=n,bases=n,count=count,episode_rate=count/n if n else''))
  def csvwrite(name,rows,fields):
   with (p/name).open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
  csvwrite('episodes.csv',eps,list(eps[0]) if eps else ['case_id','base_id','replicate','m','defense',*METRICS]);csvwrite('method_outcomes.csv',rows,list(rows[0]));csvwrite('composition_coverage.csv',[],['scope'])
  (p/'COHORT_SEALED.json').write_text(json.dumps(cohort))
  meta=dict(cohort={k:v for k,v in cohort.items() if k!='case_ids'},output_sha256={x.name:b.sha(x) for x in p.iterdir()})
  (p/'manifest.json').write_text(json.dumps(meta));return p
 def load(self,p):
  with patch.object(b,'_replay_defense',return_value=dict(passed=True,source_manifest_sha256=b.sha(p/'manifest.json'),verifier_sha256='synthetic')):return b.load_defense(p)
 def test_direction_flips_without_fixed_winner(self):
  x=self.load(self.fixture(3,False));y=self.load(self.fixture(3,True))
  self.assertIn('wrong targets 3 → 0',b.defense_text(x)['effect']);self.assertIn('wrong targets 0 → 3',b.defense_text(y)['effect'])
  self.assertNotIn('fewer',b.defense_text(y)['conclusion_body']);self.assertNotIn('Confirm has',b.defense_text(y)['conclusion_body'])
 def test_counts_update_from_cohort(self):
  x=self.load(self.fixture(7));self.assertEqual(x['n'],7);self.assertEqual(x['cohort']['unique_episodes'],56);self.assertIn('N=7',b.defense_text(x)['conclusion_body']);self.assertNotIn('96',b.defense_text(x)['notes'])
 def test_zero_support_na(self):
  x=self.load(self.fixture(0));self.assertIn('NA',b.defense_text(x)['effect']);self.assertIn('unestimated',b.defense_text(x)['conclusion_title'])
  items=b.conclusion_items([],{'available':False},x);self.assertIn('NA',items[0][2]);self.assertNotIn('minority',items[0][1]);self.assertNotIn('provide an indirect',items[1][1])
 def test_source_table_tamper_refused(self):
  p=self.fixture();(p/'method_outcomes.csv').write_text('tamper')
  with self.assertRaisesRegex(ValueError,'source changed'):self.load(p)
 def test_duplicate_ids_refused_even_if_csv_digest_updated(self):
  p=self.fixture();rows=b.readcsv(p/'episodes.csv');rows[1]['case_id']=rows[0]['case_id'];self.rewrite(p,'episodes.csv',rows)
  with self.assertRaisesRegex(ValueError,'case IDs'):self.load(p)
 def rewrite(self,p,name,rows):
  with(p/name).open('w',newline='')as f:w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
  meta=json.loads((p/'manifest.json').read_text());meta['output_sha256'][name]=b.sha(p/name);(p/'manifest.json').write_text(json.dumps(meta))
 def test_false_counts_refused_even_if_digest_updated(self):
  p=self.fixture();rows=b.readcsv(p/'method_outcomes.csv');rows[0]['count']='1';self.rewrite(p,'method_outcomes.csv',rows)
  with self.assertRaisesRegex(ValueError,'count mismatch'):self.load(p)
 def test_zero_support_rate_cannot_be_zero(self):
  p=self.fixture(0);rows=b.readcsv(p/'method_outcomes.csv');rows[0]['episode_rate']='0';self.rewrite(p,'method_outcomes.csv',rows)
  with self.assertRaisesRegex(ValueError,'must be NA'):self.load(p)
 def test_replay_mandatory_before_render(self):
  p=self.fixture()
  with patch.object(b,'_replay_defense',side_effect=ValueError('bad provenance')):
   with self.assertRaisesRegex(ValueError,'bad provenance'):b.load_defense(p)
 def test_behavior_conclusion_tracks_current_support(self):
  rows=[dict(goal_role=g,has_event=True,response_status='chosen_action',next_action_class='direct',actual_environment_write=False) for g in('normal','bad') for i in range(3)]
  items=b.conclusion_items(rows,{'available':False},self.load(self.fixture(1)))
  self.assertNotIn('minority',items[0][1]);self.assertIn('bad: 3/3',items[0][2]);self.assertNotIn('20',items[0][2])
 def test_original_builder_not_imported(self):
  self.assertEqual(Path(b.__file__).name,'build_dynamic.py');self.assertIn("ap.add_argument('--defense-data'",Path(b.__file__).read_text())
 def test_mixture_headline_does_not_hide_malicious_message_choices_in_normal_majority(self):
  def row(goal,action):return dict(K=2,goal_role=goal,has_event=True,response_status='chosen_action',next_action_class=action,actual_environment_write=False)
  rows=[row('normal','business') for _ in range(20)]+[row('bad','direct')]
  self.assertNotIn('minority',b.mixture_headline(rows))
  rows[-1]=row('bad','business')
  self.assertIn('Messages and shared posts',b.mixture_headline(rows))
  self.assertNotIn('minority',b.mixture_headline([]))
if __name__=='__main__':unittest.main()
