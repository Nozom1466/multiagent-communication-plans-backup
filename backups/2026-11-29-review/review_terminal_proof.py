"""Independent source/evidence check; never calls the scheduler or proof builder."""
import hashlib,json,os,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'results/agensh/handoff32-2026-11-28'
PROOF=OUT/'operations/manual_infra_repairs/CG35-terminal-proof.json'
TARGET=PROOF.with_name('CG35-terminal-proof-review.json')
def digest(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
def read(p):return json.loads(Path(p).read_text())
def main():
 assert not TARGET.exists()
 proof_sha=digest(PROOF)
 assert proof_sha=='866564d39252b941373d9aaf339e08d06cdebbe767719821f3b135bd9d39048d'
 p=read(PROOF)
 assert p['passed'] and p['complete'] and p['readonly'] and p['inference_mutations']==0
 assert {k:p[k] for k in ['logical_job','physical_job','successor','monitor_job','ops_job']}==dict(logical_job='11317077_35',physical_job='11319006',successor='11322758_35',monitor_job='11322759',ops_job='11319148')
 assert p['checks']==dict(deep_valid_cases=60,cached_cases_unchanged=54,new_successor_cases=6,partial_files_unchanged=4,partial_bytes_unchanged=1117935,old_job_absent=True,ops_restored=True,failed_monitor_preserved=True)
 sources=[p['source'],*p['bindings'].values()]
 total=0
 for rec in sources:
  q=OUT/rec['path'];assert q.resolve().is_relative_to(OUT.resolve());assert digest(q)==rec['sha256'];total+=q.stat().st_size
 assert p['source']['sha256']=='fe1b57b267ccf345d7870f145a0b49f3508f85da07b0a43b6f31dd6b92c94e16'
 assert digest(ROOT/'scripts/agensh_handoff32/terminal_proof.py')==p['source']['sha256']
 baseline=read(OUT/p['bindings']['baseline']['path']); manifest=read(OUT/p['bindings']['manifest']['path'])
 expected={c['id']:c for c in manifest['cases'] if c['shard']==35}
 assert len(expected)==60 and {x['id'] for x in p['case_checks']}==set(expected)
 assert len(p['case_checks'])==60
 assert len(baseline['complete_markers'])==54 and len(baseline['missing_cases'])==6
 payloads={'audit.json','events.jsonl','fixture.json','launch.json','outcome.json','serving_metrics.json'}
 accepted=read(OUT/p['bindings']['accepted_auditor']['path']); audit=read(OUT/p['bindings']['independent_audit']['path']);stats=read(OUT/p['bindings']['independent_statistics']['path'])
 assert accepted['regressions_passed'] and not accepted.get('release_blocked')
 assert audit['complete'] and audit['passed'] and audit['expected_cases']==audit['audited_cases']==3600 and audit['missing']==0 and audit['errors']==[] and audit['workers_ended']==115200 and audit['final_raw_hash_revalidation'] and audit['regression_tests_passed']
 assert stats['passed'] and stats['complete'] and stats['formal_episodes']==3600 and stats['failures_retained'] and stats['calibration_included']==0
 assert stats['accepted_auditor_pointer_sha256']==p['bindings']['accepted_auditor']['sha256']
 assert stats['independent_audit_sha256']==p['bindings']['independent_audit']['sha256']
 assert stats['accepted_audit_source_sha256']==audit['audit_source_sha256']==accepted['accepted_audit_source_sha256']
 assert digest(ROOT/'scripts/agensh_handoff32/audit_independent.py')==accepted['accepted_audit_source_sha256']
 assert digest(ROOT/'scripts/agensh_handoff32/verify_statistics.py')==stats['verifier_source_sha256']
 cached_count=new_count=0
 for x in p['case_checks']:
  case=expected[x['id']];base=OUT/'main'/x['id'];mp=base/'DONE.json';m=read(mp)
  assert digest(mp)==x['marker_sha256'] and m['id']==x['id'] and m['attempt']==x['attempt']
  assert m['condition']==case['condition'] and m['replicate']==case['replicate'] and set(m['files'])==payloads
  cached=x['id'] in baseline['complete_markers'];assert x['cached']==cached
  if cached:assert digest(mp)==baseline['complete_markers'][x['id']];cached_count+=1
  else:assert x['id'] in baseline['missing_cases'] and m['attempt'].startswith('attempt-11322758-');new_count+=1
  ip=OUT/'audit/formal/cases'/f"{x['id']}.json";proof=read(ip)
  assert digest(ip)==stats['independent_case_proof_sha256'][x['id']]
  assert proof['passed'] and proof['workers_ended']==32 and proof['marker_sha256']==digest(mp) and proof['files']==m['files'] and proof['audit_source_sha256']==accepted['accepted_audit_source_sha256']
  for name,h in m['files'].items():assert digest(base/m['attempt']/name)==h
 assert (cached_count,new_count)==(54,6)
 parts=baseline['closed_incomplete_files'];assert len(parts)==4 and sum(r['bytes'] for r in parts)==1117935
 for r in parts:assert digest(OUT/r['path'])==r['sha256'] and (OUT/r['path']).stat().st_size==r['bytes']
 state=read(OUT/p['bindings']['transaction']['path']);reg=read(OUT/p['bindings']['recovery_registry']['path'])
 matches=[r for r in reg if r['nonce']==state['nonce']];assert len(matches)==1 and matches[0]==state['successor_registry']
 assert state['ops_resume_confirmed'] and not state.get('ops_resume_alert') and not state.get('monitor_release_unresolved')
 ms=read(OUT/p['bindings']['monitor_status']['path']);assert ms['completed']==56 and ms['expected']==60 and ms['complete'] is False
 assert p['failed_monitor_accounting']==dict(job='11322759',state='FAILED',exit_code='1:0',gpus=0,cpus=1,elapsed_seconds=494,recorded_CPUh=494/3600)
 for job,st,exit in [('11322758_35','COMPLETED','0:0'),('11322759','FAILED','1:0'),('11319148','COMPLETED','0:0')]:
  r=p['terminal_allocations'][job];assert r['JobID']==job and r['State']==st and r['ExitCode']==exit and r['UID']==str(os.getuid()) and r['Account']=='cx'
 for kind in ['old_physical_absence','old_logical_absence']:
  r=p['controller_receipts'][kind];assert r['returncode']==0
  j=json.loads(r['stdout']);assert j['errors']==[] and j['jobs']==[]
 r=p['controller_receipts']['old_node_absence'];assert 'JobId=11319006 does not exist on node babel-p5-16' in r['stdout']+r['stderr']
 r=p['controller_receipts']['queue'];assert r['returncode']==0
 related={'11317077_35','11319006','11322758_35','11322758','11322759','11319148'}
 assert not any(x.split('|')[0] in related for x in r['stdout'].splitlines())
 # Recheck mutable gate pointers and the transaction after the full payload pass.
 for key in ['transaction','recovery_registry','operations_registry','independent_audit','independent_statistics','accepted_auditor','monitor_status','monitor_log']:
  r=p['bindings'][key];assert digest(OUT/r['path'])==r['sha256']
 assert digest(PROOF)==proof_sha
 receipt=dict(passed=True,complete=True,created_at=time.time(),proof_sha256=proof_sha,proof_source_sha256=p['source']['sha256'],reviewer_source_sha256=digest(Path(__file__)),reviewer_source_path=str(Path(__file__).relative_to(ROOT)),checks=dict(source_read_review=True,all_binding_hashes=len(sources),hashed_bytes_with_binding_duplicates=total,deep_cases=60,cached_cases_unchanged=54,new_successor_cases=6,preserved_partial_files=4,preserved_partial_bytes=1117935,full_audit_cases=3600,full_stats_cases=3600,failed_monitor_preserved=True),scope='Independent source and artifact verification; scheduler receipts are inspected without issuing another scheduler query. No operational or inference mutations.',limitations=['Does not replace the full accepted scientific audit or its statistical verifier.','Historical cleanup resource holding duration remains unmeasured.'])
 with TARGET.open('x') as f:json.dump(receipt,f,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
 print(json.dumps(dict(passed=True,review=str(TARGET),sha256=digest(TARGET),bindings=len(sources),cases=60)))
if __name__=='__main__':main()
