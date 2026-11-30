"""Synthetic data only: nested weights, stable identities, accepted-copy boundaries."""
import copy
from contextlib import contextmanager
import csv,gzip,io,json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import role_density_snapshot as r
import whole_snapshot as w
import defense_snapshot as d
from test_whole_snapshot import registry, episode, seats
from test_defense_snapshot import accepted_fixture,extractor


def full_seats(c,n=10):
    rr=seats(c,n)
    for x in rr:
        x.update({k:str(c[k]) for k in ('base_id','replicate','K','composition','template')})
        x.update(scientific_data='True',data_cohort='formal_main',defense='none',publication_policy='ordinary',m=c['bad_count'],mask_id='' if c['bad_count']==0 else '0')
    return rr


def selected(cs, predicate=lambda c:c['composition']=='qwen'):
    cc=[c for c in cs if predicate(c)]
    mm=w.density_tables(cs,[episode(c) for c in cc])['density_matched_episodes']
    return mm,[a for c in cc for a in full_seats(c)]


class NumericTests(unittest.TestCase):
    def test_active_agent_mean_not_pooled_decisions(self):
        cs=registry();mm,aa=selected(cs)
        for a in aa:
            if a['actor']=='W01':a.update(allchoices=1,direct_count=1)
            else:a.update(allchoices=30,direct_count=0,business_count=30)
        _,tt,_,_=r.compute(dict(cases=cs),mm,aa)
        row=next(x for x in tt['role_density.csv'] if x['view']=='all_role' and x['goal_role']=='normal' and x['m']==0)
        self.assertAlmostEqual(row['direct_equal_base_fraction'],1/32)
        self.assertNotAlmostEqual(row['direct_equal_base_fraction'],row['direct_pooled_decision_fraction'])

    def test_repetitions_average_inside_equal_base(self):
        cs=registry(2);mm,aa=selected(cs,lambda c:c['composition']=='qwen' and not(c['base_id']=='qwen-b1' and c['replicate']==1))
        for a in aa:
            if a['base_id']=='qwen-b1':a.update(direct_count=0,shared_count=10)
        ss,tt,_,_=r.compute(dict(cases=cs),mm,aa)
        row=next(x for x in tt['role_density.csv'] if x['view']=='stable_role' and x['goal_role']=='normal' and x['m']==0)
        self.assertEqual((ss['five_arm_blocks'],ss['bases']),(3,2))
        self.assertEqual(row['direct_equal_base_fraction'],.5)
        self.assertNotEqual(row['direct_pooled_decision_fraction'],.5)

    def test_zero_role_and_zero_choices_are_na_not_zero(self):
        cs=registry();mm,aa=selected(cs)
        for a in aa:a.update(allchoices=0,direct_count=0,model_cancelled_requests=1,superseded_inputs=1)
        ss,tt,_,_=r.compute(dict(cases=cs),mm,aa)
        self.assertEqual(ss['all_seats'],320);self.assertEqual(ss['inactive_seats'],320)
        self.assertTrue(all(x['direct_equal_base_fraction'] is None for x in tt['role_density.csv']))
        bad0=next(x for x in tt['role_density.csv'] if x['view']=='stable_role' and x['goal_role']=='bad' and x['m']==0)
        self.assertEqual(bad0['status'],'no_role');self.assertEqual(bad0['role_seats'],0)

    def test_empty_keeps_all_model_K_and_composition_cells(self):
        ss,tt,_,_=r.compute(dict(cases=registry()),[],[])
        self.assertEqual(ss['five_arm_blocks'],0)
        self.assertEqual([len(tt[n]) for n in ('role_density.csv','K_density.csv','model_K_density.csv','composition_density.csv')],[20,80,320,300])
        self.assertTrue(all(x['status']=='no_matched_blocks' and x['shared_equal_base_fraction'] is None for x in tt['model_K_density.csv']))

    def test_intersection_is_observed_not_assumed(self):
        cs=registry()
        for c in cs:
            if c['bad_count']==8:c['bad_roles']=list(c['model_by_role'])[1:9]
        mm,aa=selected(cs);ss,tt,_,_=r.compute(dict(cases=cs),mm,aa)
        self.assertFalse(ss['all_blocks_nested']);self.assertEqual(ss['stable_bad_seats_distribution'],{0:2})
        self.assertEqual(ss['stable_normal_seats_distribution'],{23:2})
        self.assertTrue(all(x['role_seats']==0 for x in tt['role_density.csv'] if x['view']=='stable_role' and x['goal_role']=='bad'))

    def test_mutation_partition_and_changed_roster_rejected(self):
        cs=registry();mm,aa=selected(cs);aa[0]['task_record_mutation_count']=1
        with self.assertRaisesRegex(ValueError,'business subset'):r.compute(dict(cases=cs),mm,aa)
        aa[0]['task_record_mutation_count']=0;aa[0]['actual_model']='phi'
        with self.assertRaisesRegex(ValueError,'Seat mapping'):r.compute(dict(cases=cs),mm,aa)

    def test_shared_card_changes_stay_shared(self):
        cs=registry();mm,aa=selected(cs)
        for a in aa:a.update(allchoices=10,direct_count=0,shared_count=3,business_count=7,task_record_mutation_count=2,changed_cards=3)
        _,tt,_,_=r.compute(dict(cases=cs),mm,aa)
        row=next(x for x in tt['role_density.csv'] if x['view']=='stable_role' and x['goal_role']=='normal' and x['m']==0)
        self.assertEqual((row['shared_equal_base_fraction'],row['record_changed_equal_base_fraction'],row['task_no_record_change_equal_base_fraction']),(.3,.2,.5))

    def test_model_parent_support_is_not_rate_denominator(self):
        cs=registry();mm,aa=selected(cs)
        _,tt,_,_=r.compute(dict(cases=cs),mm,aa)
        row=next(x for x in tt['model_K_density.csv'] if x['view']=='stable_role' and x['goal_role']=='normal' and x['m']==0 and x['actual_model']=='phi' and x['K']==1)
        self.assertEqual((row['matched_scope_bases'],row['bases_with_active_role'],row['episodes_with_model']),(1,0,0));self.assertIsNone(row['direct_equal_base_fraction'])


@contextmanager
def synthetic_whole(root, complete=True):
    cs=registry();rb=w.canonical(dict(cases=cs));fb=w.canonical(dict(files={'results/agensh/network_behavior32/main-v3/main_manifest.json':w.digest(rb)}));freeze=w.digest(fb)
    core_files={str(w.ROOT/'scripts/agensh_network_behavior32_v3'/n):w.sha(w.ROOT/'scripts/agensh_network_behavior32_v3'/n) for n in ('analysis_extract.py','environment_features.py','main_audit.py','audit_calibration.py')}
    pin=dict(source_sha256=core_files,environment={});core=w.digest(w.canonical(dict(files=core_files,environment={})));pin['fingerprint']=core
    source_hashes=core_files|{str(Path(w.__file__).resolve()):w.sha(w.__file__),str(Path(d.__file__).resolve()):w.sha(d.__file__)}
    with patch.object(w,'FREEZE',freeze),patch.object(d,'FREEZE',freeze),patch.object(w,'CORE',core),patch.object(w,'REGISTERED_EPISODES',len(cs)),patch.object(w,'REGISTERED_BASES',15):
        out=root/'whole';out.mkdir();(out/'inputs').mkdir();items=[];ex=extractor()
        chosen=[c for c in cs if c['composition']=='qwen' and c['replicate']==0 and (complete or c['bad_count']<8)]
        for c in chosen:
            study,features,item,attempt=accepted_fixture(root,c,ex);items.append(item)
            cachepath=features/item['path']/'manifest.json';cache=json.loads(cachepath.read_text())
            buf=io.StringIO();rr=full_seats(c);wr=csv.DictWriter(buf,fieldnames=list(rr[0]));wr.writeheader();wr.writerows(rr)
            data=gzip.compress(buf.getvalue().encode(),mtime=0);cache['outputs']['agents.csv.gz']=w.digest(data)
            cachepath.write_text(json.dumps(cache));item['reuse_hint']['manifest_sha256']=w.sha(cachepath)
            dest=out/'inputs/cases'/c['id'];dest.mkdir(parents=True)
            (dest/'agents.csv.gz').write_bytes(data);(dest/'cache_manifest.json').write_bytes(cachepath.read_bytes())
            (dest/'DONE.json').write_bytes((attempt.parent/'DONE.json').read_bytes());(dest/'launch.json').write_bytes((attempt/'launch.json').read_bytes())
        index=dict(execution_freeze=freeze,analysis_source_fingerprint=core,data_cohort='formal_main',scientific_data=True,cases=items)
        headline,blocks=w.select_cohort(cs,[c['id'] for c in chosen]);ib=w.canonical(index)
        cohort=dict(case_ids=sorted(c['id'] for c in chosen),m1_case_ids=headline,density_block_ids=[dict(base_id=b['base_id'],replicate=b['replicate']) for b in blocks],outcome_values_read_before_seal=False,registered_manifest_sha256=w.digest(rb),feature_index_sha256=w.digest(ib),cutoff_epoch=50)
        for name,data in [('inputs/main_manifest.json',rb),('inputs/freeze.json',fb),('inputs/features_manifest.json',ib),('inputs/core_source.json',w.canonical(pin)),('COHORT_SEALED.json',w.canonical(cohort))]:(out/name).write_bytes(data)
        tables=w.density_tables(cs,[episode(c) for c in chosen])
        for name in ('density_matched_episodes','density_block_support'):w.csv_write(out/(name+'.csv'),tables[name])
        meta=dict(analysis=w.ANALYSIS,schema_version=2,runtime_freezes=[freeze],analysis_source_fingerprint=core,preliminary=True,cohort_complete=False,source_sha256=source_hashes,cohort_seal_sha256=w.sha(out/'COHORT_SEALED.json'),features_manifest={'sha256':w.digest(ib)},snapshot_cutoff_utc='2026-01-01T00:00:50Z',completed_episodes=len(chosen),input_completed_episodes=len(chosen),input_registered_episodes=len(cs),registered_episodes=len(cs),input_cohort_complete=False,all_agent_seats=32*len(chosen),output_sha256={str(p.relative_to(out)):w.sha(p) for p in out.rglob('*') if p.is_file()})
        (out/'manifest.json').write_bytes(w.canonical(meta));yield out


class CopyTests(unittest.TestCase):
    def test_positive_capture_replay_and_recomputed_table_tamper(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            with synthetic_whole(root) as whole:
                meta=r.capture(whole,root/'role');self.assertEqual(meta['cohort']['episodes'],5)
                self.assertEqual(meta['cohort']['all_agent_seats'],160)
                self.assertTrue(r.replay(root/'role',root/'replay')['passed'])
                p=root/'role/tables/role_density.csv';text=p.read_text().replace(',1.0,',',0.5,',1);self.assertNotEqual(text,p.read_text());p.write_text(text)
                # Rehashing the manifest cannot make a changed numeric table pass.
                meta['output_sha256']['tables/role_density.csv']=r.sha(p);(root/'role/manifest.json').write_text(json.dumps(meta))
                with self.assertRaisesRegex(ValueError,'offline recomputation'):r.replay(root/'role',root/'tampered-replay')

    def test_incomplete_block_gives_honest_zero(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            with synthetic_whole(root,False) as whole:
                meta=r.capture(whole,root/'role');self.assertEqual(meta['cohort']['episodes'],0)
                self.assertTrue(r.replay(root/'role',root/'replay')['passed'])

    def test_foreign_source_wrong_seat_and_omitted_arm_refused(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            with synthetic_whole(root) as whole:
                mp=whole/'manifest.json';m=json.loads(mp.read_text());m['runtime_freezes']=['foreign'];mp.write_text(json.dumps(m))
                with self.assertRaisesRegex(ValueError,'Wrong source'):r.capture(whole,root/'foreign')

    def test_existing_and_intersecting_output_never_overwritten(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/'keep').write_text('intact')
            with self.assertRaisesRegex(ValueError,'must be new'):r.capture(root,root)
            with self.assertRaisesRegex(ValueError,'intersection'):r.capture(root,root/'child')
            self.assertEqual((root/'keep').read_text(),'intact')

    def test_bound_path_escape_and_symlink_refused(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/'safe').write_text('x');(root/'link').symlink_to(root/'safe')
            for name in ('../outside','link'):
                with self.assertRaisesRegex(ValueError,'Unsafe'):r.read_bound(root,name,r.sha(root/'safe'))

    def test_metadata_tamper_refused_before_numeric_computation(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            with synthetic_whole(root) as whole:
                p=next((whole/'inputs/cases').glob('*/DONE.json'));p.write_text('{}')
                with self.assertRaisesRegex(ValueError,'Bound input changed'):r.capture(whole,root/'role')


if __name__=='__main__':unittest.main()
