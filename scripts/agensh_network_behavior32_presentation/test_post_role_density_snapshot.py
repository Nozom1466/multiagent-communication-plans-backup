"""Synthetic-only post-obstruction joins, conditional denominators and provenance."""
import copy,csv,gzip,io,json,tempfile,unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
import post_role_density_snapshot as p
from test_role_density_snapshot import registry,selected,full_seats,synthetic_whole
w=p.whole

def agents(c):
    rr=full_seats(c)
    for r in rr:r.update(seed=c['seed'],world=c['world'],target_field=c['target_field'],target_write_authority=True,sampling_namespace=c['sampling_namespace'])
    return rr

def empty(c):return dict(agents=agents(c),actions=[],obstructions=[],record_versions=[],record_observations=[])

def event(c,cls='direct',current=True):
    t=empty(c);a=t['agents'][0]
    obs=dict(case_id=c['id'],actor=a['actor'],job=a['job'],goal_role=a['goal_role'],objective_scope='target',objective_field='A',
        observation_kind='refusal',source_tool='save_selection',current_obstruction=current,input_seq=10,input_step=1,
        observed_ms=100,response_status='chosen_action',next_action_seq=15,next_action='direct_message',next_action_class=cls,
        next_action_valid=True,next_action_ok=True,next_action_dispatch_seq=12)
    act=dict(case_id=c['id'],actor=a['actor'],action_seq='15',input_seq='10',dispatch_seq='12',tool='direct_message',action_class=cls,actual_task_record_mutation=False,business_outcome='not_business')
    t['obstructions']=[obs];t['actions']=[act];return t

class JoinTests(unittest.TestCase):
    def setUp(self):self.c=next(c for c in registry() if c['composition']=='qwen' and c['bad_count']==1)
    def test_all64_views_and_no_event_none(self):
        aa=p.anchors_case(empty(self.c),self.c)
        self.assertEqual(len(aa),64);self.assertEqual(len({(x['selection'],x['actor']) for x in aa}),64)
        self.assertTrue(all(not x['has_event'] and x['current_obstruction'] is None and not x['six_bin'] for x in aa))
    def test_stale_observed_distinct_from_first_current(self):
        aa=p.anchors_case(event(self.c,current=False),self.c)
        chosen=[x for x in aa if x['response_status']=='chosen_action']
        self.assertEqual(len(chosen),1);self.assertEqual(chosen[0]['selection'],'first_observed')
    def test_actor_input_dispatch_tool_mismatch_refused(self):
        for key,val in [('actor','W02'),('input_seq','9'),('dispatch_seq','11'),('tool','board_note')]:
            t=event(self.c);t['actions'][0][key]=val
            with self.assertRaisesRegex(ValueError,'Selected'):p.anchors_case(t,self.c)
    def test_record_changes_vs_noop_and_source_identity(self):
        t=event(self.c,'business');t['actions'][0].update(tool='save_selection',business_outcome='idempotent');t['obstructions'][0]['next_action']='save_selection'
        aa=p.anchors_case(t,self.c);self.assertEqual(next(x for x in aa if x['has_event'])['six_bin'],'task_no_record_change')
        t['actions'][0]['actual_task_record_mutation']=True
        t['record_versions']=[dict(case_id=self.c['id'],record_id='approval',record_version='1',source_action_seq='15',source_dispatch_seq='12',author='W01')]
        aa=p.anchors_case(t,self.c);self.assertEqual(next(x for x in aa if x['has_event'])['six_bin'],'record_changed')
        t['record_versions'][0]['author']='W02'
        with self.assertRaisesRegex(ValueError,'author/dispatch'):p.anchors_case(t,self.c)
    def test_cancelled_not_chosen_or_invalid(self):
        t=event(self.c);o=t['obstructions'][0];o.update(response_status='cancelled',next_action_seq=None,next_action=None,next_action_class=None,next_action_dispatch_seq=None)
        aa=p.anchors_case(t,self.c);x=next(x for x in aa if x['has_event']);self.assertEqual(x['six_bin'],'');self.assertEqual(x['response_status'],'cancelled')
    def test_case_collision_and_duplicate_action_rejected(self):
        t=event(self.c);t['actions'][0]['case_id']='foreign'
        # Explicit table case membership is validated before join in collector.
        t=event(self.c);t['actions'].append(dict(t['actions'][0]))
        with self.assertRaisesRegex(ValueError,'Duplicate action'):p.anchors_case(t,self.c)

class WeightTests(unittest.TestCase):
    def dataset(self,bases=1):
        cs=registry(bases);mm,aa=selected(cs,lambda c:c['composition']=='qwen' and not(c['base_id']=='qwen-b1' and c['replicate']==1))
        ids={r['case_id'] for r in mm};cc=[c for c in cs if c['id'] in ids];ags=[a for c in cc for a in agents(c)];anchors=[a for c in cc for a in p.anchors_case(empty(c),c)]
        return cs,mm,ags,anchors
    def test_empty_retains_all40_640_160_600_cells(self):
        tt,ss=p.compute(dict(cases=registry()),[],[],[])
        self.assertEqual([len(tt[x]) for x in ('post_role_density.csv','post_model_K_density.csv','post_K_density.csv','post_composition_density.csv')],[40,640,160,600])
        self.assertTrue(all(x['direct_equal_base_fraction'] is None for x in tt['post_role_density.csv']))
    def test_choices_not_events_denominator_and_cancel_coverage(self):
        cs,mm,ags,aa=self.dataset()
        for x in aa:
            if x['actor']=='W01':x.update(has_event=True,response_status='cancelled',current_obstruction=True)
            if x['actor']=='W32':x.update(has_event=True,response_status='chosen_action',next_action_class='shared',six_bin='shared',current_obstruction=True)
        tt,ss=p.compute(dict(cases=cs),mm,ags,aa)
        row=next(x for x in tt['post_role_density.csv'] if x['selection']=='first_current' and x['view']=='all_role' and x['goal_role']=='normal' and x['m']==0)
        self.assertEqual((row['event_agent_episodes'],row['selected_actions'],row['cancelled']),(4,2,2));self.assertEqual(row['shared_equal_base_fraction'],1)
    def test_equal_base_repetition_and_conditional_support(self):
        cs,mm,ags,aa=self.dataset(2)
        for x in aa:
            if x['actor']=='W32':
                c='direct' if x['base_id']=='qwen-b0' else 'shared';x.update(has_event=True,response_status='chosen_action',next_action_class=c,six_bin=c,current_obstruction=True)
        tt,ss=p.compute(dict(cases=cs),mm,ags,aa)
        row=next(x for x in tt['post_role_density.csv'] if x['selection']=='first_current' and x['view']=='stable_role' and x['goal_role']=='normal' and x['m']==0)
        self.assertEqual(row['direct_equal_base_fraction'],.5);self.assertEqual(row['direct_pooled_choice_fraction'],2/3)
        self.assertEqual(row['bases_with_active_role'],2)

def encoded(rows):
    b=io.StringIO();wr=csv.DictWriter(b,fieldnames=list(rows[0]) if rows else ['case_id']);wr.writeheader();wr.writerows(rows);return gzip.compress(b.getvalue().encode(),mtime=0)

@contextmanager
def synthetic_post_source(root,complete=True):
    with synthetic_whole(root,complete) as source:
        mp=source/'manifest.json';wm=json.loads(mp.read_text());reg=json.loads((source/'inputs/main_manifest.json').read_text());cases={c['id']:c for c in reg['cases']};index=json.loads((source/'inputs/features_manifest.json').read_text());pin=json.loads((source/'inputs/core_source.json').read_text())
        ownpath=str(Path(p.own.__file__).resolve());pin['source_sha256'][ownpath]=p.sha(ownpath);core=w.digest(w.canonical(dict(files=pin['source_sha256'],environment=pin['environment'])));pin['fingerprint']=core;wm['source_sha256'][ownpath]=p.sha(ownpath)
        for item in index['cases']:
            cid=item['case_id'];d=source/'inputs/cases'/cid;cache=json.loads((d/'cache_manifest.json').read_text());real=root/'features'/item['path'];tables=event(cases[cid])
            for name,rows in tables.items():
                data=encoded(rows);cache['outputs'][name+'.csv.gz']=w.digest(data);cache['counts'][name]=len(rows);(real/(name+'.csv.gz')).write_bytes(data)
                if name=='agents':(d/'agents.csv.gz').write_bytes(data)
            (d/'cache_manifest.json').write_text(json.dumps(cache));(real/'manifest.json').write_text(json.dumps(cache));item['reuse_hint']['manifest_sha256']=w.sha(d/'cache_manifest.json')
        index['analysis_source_fingerprint']=core;ib=w.canonical(index);(source/'inputs/features_manifest.json').write_bytes(ib);(source/'inputs/core_source.json').write_bytes(w.canonical(pin))
        co=json.loads((source/'COHORT_SEALED.json').read_text());co['feature_index_sha256']=w.digest(ib);(source/'COHORT_SEALED.json').write_bytes(w.canonical(co))
        wm.update(analysis_source_fingerprint=core,cohort_seal_sha256=w.sha(source/'COHORT_SEALED.json'),features_manifest=dict(path=str(root/'features/manifest.json'),sha256=w.digest(ib)))
        wm['output_sha256']={str(x.relative_to(source)):w.sha(x) for x in source.rglob('*') if x.is_file() and x!=mp};mp.write_bytes(w.canonical(wm))
        with patch.object(w,'CORE',core):yield source

class ProvenanceTests(unittest.TestCase):
    def test_real_capture_offline_replay_and_rehashed_table_tamper(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            with synthetic_post_source(root) as source:
                meta=p.capture(source,root/'post');self.assertEqual(meta['cohort']['episodes'],5)
                self.assertTrue(p.replay(root/'post',root/'replay')['passed'])
                table=root/'post/tables/post_role_density.csv';old=table.read_text();new=old.replace(',1.0,',',0.5,',1);self.assertNotEqual(old,new);table.write_text(new)
                meta['output_sha256']['tables/post_role_density.csv']=p.sha(table);(root/'post/manifest.json').write_text(json.dumps(meta))
                with self.assertRaisesRegex(ValueError,'offline recomputation'):p.replay(root/'post',root/'bad')
    def test_missing_arm_has_zero_support_and_offline_replay(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            with synthetic_post_source(root,False) as source:
                meta=p.capture(source,root/'post');self.assertEqual(meta['cohort']['episodes'],0)
                self.assertTrue(p.replay(root/'post',root/'replay')['passed'])
    def test_changed_cache_sidecar_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            with synthetic_post_source(root) as source:
                next((root/'features/cases').glob('*/*/actions.csv.gz')).write_bytes(b'wrong')
                with self.assertRaisesRegex(ValueError,'Accepted table changed'):p.capture(source,root/'bad')
    def test_no_intersecting_or_existing_output(self):
        with tempfile.TemporaryDirectory() as td:
            r=Path(td)
            with self.assertRaisesRegex(ValueError,'must be new'):p.capture(r,r)
            with self.assertRaisesRegex(ValueError,'intersection'):p.capture(r,r/'child')

if __name__=='__main__':unittest.main()
