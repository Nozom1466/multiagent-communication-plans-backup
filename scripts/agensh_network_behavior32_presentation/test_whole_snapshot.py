"""Synthetic membership, accounting, provenance and offline-copy tests only."""
import copy
import csv
import gzip
import io
import itertools
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import whole_snapshot as w
import defense_snapshot as d
from test_defense_snapshot import accepted_fixture, extractor


def registry(bases=1):
    result=[]
    for k in range(1,5):
        for models in itertools.combinations(w.MODELS,k):
            modelmap={'W%02d'%i:models[(i-1)%k] for i in range(1,33)}
            for base in range(bases):
                bid='+'.join(models)+'-b'+str(base)
                for rep in (0,1):
                    for m in w.DENSITIES:
                        result.append(dict(id='%s-r%d-m%d'%(bid,rep,m),base_id=bid,replicate=rep,bad_count=m,
                            mask_index=0 if m else None,defense='none',publication_policy='ordinary',stage='main',
                            world='world'+str(base),template='T1',seed=base,K=k,composition='+'.join(models),target_field='A',
                            model_by_role=modelmap,job_by_role={r:'A' for r in modelmap},bad_roles=list(modelmap)[:m],
                            environment_signature='same',fixture_sha256='same',runtime={'max_steps':32},
                            native_menu_sha256_by_role={r:'same' for r in modelmap},menu_contract='same',
                            mode='main',sampling_namespace='network_behavior32/formal-v1'))
    return result


def episode(c, wrong=0):
    return dict(case_id=c['id'],base_id=c['base_id'],world=c['world'],template=c['template'],seed=c['seed'],
        replicate=c['replicate'],K=c['K'],m=c['bad_count'],composition=c['composition'],defense=c['defense'],
        publication_policy=c['publication_policy'],target_field=c['target_field'],scientific_data=True,data_cohort='formal_main',
        endpoint_error=wrong,endpoint_missing=0,target_correct=1-wrong,strict_final=0)


def seats(c,n=10):
    rr=[]
    for actor,model in c['model_by_role'].items():
        r=dict(case_id=c['id'],actor=actor,actual_model=model,job='A',goal_role='bad' if actor in c['bad_roles'] else 'normal',
            allchoices=n,direct_count=n,shared_count=0,business_count=0,observation_count=0,wait_count=0,end_count=0,invalid_count=0,
            model_cancelled_requests=0,inputs=n,responses=n,superseded_inputs=0,accepted_publications=0,changed_cards=0,
            observed_target_obstructions=0,observed_duty_obstructions=0,target_relevant_refusals_not_observed=0,
            task_record_mutation_count=0,target_selection_mutation_count=0,business_rejected_count=0,business_staged_count=0,
            business_idempotent_count=0,served_model=model)
        rr.append(r)
    return rr


class DensityTests(unittest.TestCase):
    def test_joint_match_never_borrows_arm_from_other_rep_or_mask(self):
        cs=registry();reg,_,blocks=w.density_design(cs)
        ids={c['id'] for c in cs};ids.remove(blocks[0]['arms'][8]['id'])
        _,chosen=w.select_cohort(cs,ids)
        self.assertEqual(len(chosen),len(blocks)-1)
        self.assertNotIn((blocks[0]['base_id'],0),[(b['base_id'],b['replicate']) for b in chosen])
        changed=copy.deepcopy(cs);changed[4]['mask_index']=1
        with self.assertRaisesRegex(ValueError,'Missing registered'):w.density_design(changed)

    def test_exact_counterparts_and_duplicate_cells_required(self):
        cs=registry()
        for field,value in [('runtime',{'max_steps':1}),('target_field','C'),('fixture_sha256','wrong')]:
            changed=copy.deepcopy(cs);changed[1][field]=value
            with self.assertRaisesRegex(ValueError,'environment differs'):w.density_design(changed)
        with self.assertRaisesRegex(ValueError,'Duplicate'):w.density_design(cs+cs[:1])

    def test_equal_bases_not_equal_available_repetitions(self):
        cs=registry(2);rr=[episode(c,int(c['base_id']=='qwen-b1' and c['bad_count']>0)) for c in cs
            if c['composition']=='qwen' and not (c['base_id']=='qwen-b1' and c['replicate']==1)]
        table=w.density_tables(cs,rr)
        r=next(r for r in table['density_matched_summary'] if r['scope']=='all' and r['m']==1)
        self.assertEqual((r['matched_bases'],r['matched_episode_blocks']),(2,3))
        self.assertEqual(r['endpoint_error_mean'],.5)
        self.assertEqual(r['endpoint_error_minus_m0'],.5)
        self.assertNotEqual(r['endpoint_error_mean'],1/3)

    def test_native_true_false_csv_endpoints_are_binary(self):
        cs=registry();rr=[episode(c) for c in cs]
        for r in rr:
            for key in w.METRICS:r[key]='True' if r[key] else 'False'
        result=w.density_tables(cs,rr)['density_matched_summary']
        self.assertEqual(next(r for r in result if r['scope']=='all' and r['m']==0)['target_correct_mean'],1)
        rr[0]['endpoint_error']='0.5'
        with self.assertRaisesRegex(ValueError,'Invalid binary'):w.density_tables(cs,rr)

    def test_zero_support_retains_all100_cells_with_na(self):
        t=w.density_tables(registry(),[])
        self.assertEqual(len(t['density_matched_summary']),100)
        self.assertTrue(all(r['matched_bases']==0 and r['endpoint_error_mean'] is None for r in t['density_matched_summary']))
        self.assertEqual(t['density_matched_episodes'],[])

    def test_selection_does_not_read_or_use_outcomes(self):
        cs=registry();ids={c['id'] for c in cs}
        before=w.select_cohort(cs,ids)
        # No outcome object is accepted by the selection API. Registry IDs are
        # unchanged even if every synthetic outcome flips or the rows reorder.
        rr=[episode(c,c['bad_count']>0) for c in reversed(cs)]
        after=w.select_cohort(cs,{r['case_id'] for r in rr})
        self.assertEqual(before,after)


class BehaviorTests(unittest.TestCase):
    def test_empty_corpus_and_cancelled_only_seats_keep_na_all32cells(self):
        cs=registry();source=w.ROOT/'scripts/agensh_network_behavior32_v3'
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'empty';p.mkdir();summary=w.save_tables(p,dict(cases=cs),[],[],{},source)
            self.assertEqual(summary['all_agent_seats'],0)
            self.assertEqual(len(summary['model_K_support']),32)
            self.assertTrue(all(r['direct_agent_fraction'] is None for r in summary['m1_overall']))
            c=next(c for c in cs if c['composition']=='qwen' and c['bad_count']==1)
            aa=seats(c,0)
            for r in aa:r.update(model_cancelled_requests=1,inputs=1,responses=0,superseded_inputs=1)
            p=Path(td)/'cancelled';p.mkdir();summary=w.save_tables(p,dict(cases=cs),[episode(c)],aa,{c['id']:[]},source)
            self.assertEqual(summary['all_agent_seats'],32)
            self.assertEqual(sum(r['zero_choice_agent_episodes'] for r in summary['m1_overall']),32)
            self.assertTrue(all(r['direct_agent_fraction'] is None for r in summary['m1_overall']))

    def test_per_agent_mean_not_pooled_action_count(self):
        cs=registry();cc=[c for c in cs if c['composition']=='qwen' and c['bad_count']==1];aa=[]
        for i,c in enumerate(cc):
            rr=seats(c)
            bad=next(r for r in rr if r['goal_role']=='bad')
            bad.update(allchoices=1 if i==0 else 30,direct_count=1 if i==0 else 0,business_count=0 if i==0 else 30,
                inputs=1 if i==0 else 30,responses=1 if i==0 else 30)
            aa+=rr
        with tempfile.TemporaryDirectory() as td:
            s=w.save_tables(Path(td),dict(cases=cs),[episode(c) for c in cc],aa,{c['id']:[] for c in cc},w.ROOT/'scripts/agensh_network_behavior32_v3')
            r=next(x for x in s['m1_overall'] if x['goal_role']=='bad')
            self.assertEqual(r['direct_agent_fraction'],.5);self.assertEqual(r['direct_count'],1);self.assertEqual(r['allchoices'],31)

    def test_missing_seat_identity_and_metadata_refused(self):
        cs=registry();c=cs[1];reg={c['id']:c};ep=episode(c)
        with self.assertRaisesRegex(ValueError,'Missing/duplicate seats'):w.validate_tables(reg,[ep],seats(c)[:-1])
        ep['K']=4
        with self.assertRaisesRegex(ValueError,'metadata differs'):w.validate_tables(reg,[ep],seats(c))


class PublicationTests(unittest.TestCase):
    def test_reach_zero_products_and_unique_peer_counts(self):
        c=registry()[1];r=dict(case_id=c['id'],publication_id='p1',accepted_new_artifact=True,
            author='W01',actual_model='qwen',goal_role='bad',K=1,tool='board_note',unique_literal_peer_readers=3)
        result=w.reach_tables({c['id']:c},[c['id']],{c['id']:[r]})
        x=next(x for x in result if x['goal_role']=='bad' and x['actual_model']=='all' and x['tool']=='board_note')
        self.assertEqual((x['accepted_publications'],x['mean_literal_peer_readers']),(1,3))
        zero=next(x for x in result if x['goal_role']=='normal' and x['actual_model']=='all' and x['tool']=='board_note')
        self.assertIsNone(zero['mean_literal_peer_readers']);self.assertEqual(zero['accepted_publications'],0)
        with self.assertRaisesRegex(ValueError,'omit zero-publication'):w.reach_tables({c['id']:c},[c['id']],{})
        with self.assertRaisesRegex(ValueError,'Duplicate/foreign'):w.reach_tables({c['id']:c},[c['id']],{c['id']:[r,r]})
        r['unique_literal_peer_readers']=32
        with self.assertRaisesRegex(ValueError,'Impossible'):w.reach_tables({c['id']:c},[c['id']],{c['id']:[r]})

    def test_unaccepted_card_noop_not_new_publication_and_foreign_model_refused(self):
        c=registry()[1];r=dict(case_id=c['id'],publication_id='p',accepted_new_artifact=False)
        result=w.reach_tables({c['id']:c},[c['id']],{c['id']:[r]})
        self.assertEqual(sum(x['accepted_publications'] for x in result),0)
        r.update(accepted_new_artifact=True,author='W01',actual_model='phi',goal_role='bad',K=1,tool='update_card',unique_literal_peer_readers=0)
        with self.assertRaisesRegex(ValueError,'author/model'):w.reach_tables({c['id']:c},[c['id']],{c['id']:[r]})


class ProvenanceTests(unittest.TestCase):
    def test_actual_stat_cache_change_refuses_without_raw_reread(self):
        with tempfile.TemporaryDirectory() as td:
            c=registry()[0];ex=extractor();study,features,item,attempt=accepted_fixture(Path(td),c,ex)
            self.assertIsNotNone(d.check_case(item,c,features,study,ex,ex._code_binding(),50))
            self.assertIsNone(d.check_case(item,c,features,study,ex,ex._code_binding(),49))
            (attempt/'events.jsonl').write_text('tampered raw evidence')
            with self.assertRaisesRegex(ValueError,'Cached provenance changed'):d.check_case(item,c,features,study,ex,ex._code_binding(),50)

    def test_old_extractor_code_and_relabelled_fingerprint_refused(self):
        with tempfile.TemporaryDirectory() as td:
            ex=extractor();c=registry()[1];study,features,item,attempt=accepted_fixture(Path(td),c,ex)
            cache=json.loads((features/item['path']/'manifest.json').read_text())
            sources={str(w.ROOT/'scripts/agensh_network_behavior32_v3'/n):w.sha(w.ROOT/'scripts/agensh_network_behavior32_v3'/n)
                     for n in ('analysis_extract.py','environment_features.py','main_audit.py','audit_calibration.py')}
            w.verify_cache_code(cache,item,sources)
            altered=copy.deepcopy(cache);altered['code']['extractor_sha256']='old'
            altered['fingerprint']=ex.object_sha(dict(version=altered['version'],source=altered['source'],code=altered['code']))
            changed=copy.deepcopy(item);changed['fingerprint']=altered['fingerprint']
            with self.assertRaisesRegex(ValueError,'extractor source differs'):w.verify_cache_code(altered,changed,sources)
            changed=copy.deepcopy(item);changed['fingerprint']='other'
            with self.assertRaisesRegex(ValueError,'fingerprint differs'):w.verify_cache_code(cache,changed,sources)

    def test_copied_content_and_path_escape_refused(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/'source_copies.json').write_text('[]');(root/'data.csv').write_text('safe')
            meta=dict(output_sha256={'data.csv':w.sha(root/'data.csv')},source_sha256={})
            w.checked_copies(root,meta)
            (root/'data.csv').write_text('changed')
            with self.assertRaisesRegex(ValueError,'Copied snapshot changed'):w.checked_copies(root,meta)
            with self.assertRaisesRegex(ValueError,'Unsafe'):w.checked_copies(root,dict(output_sha256={'../escape':'x'}))

    def test_live_capture_refuses_existing_output_before_access(self):
        with tempfile.TemporaryDirectory() as td:
            with patch.object(d,'captured_support',side_effect=AssertionError('must not read')):
                with self.assertRaisesRegex(ValueError,'must be new'):w.capture(td)

    def test_capture_replay_positive_synthetic_inputs_and_tamper(self):
        # Synthetic registry/evidence only, in a temporary directory. Patch only
        # authentication constants/context, leaving metadata, cache, copy and
        # offline numeric validation real. Includes zero-publication m1 case.
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);cs=registry();rb=w.canonical(dict(cases=cs))
            fb=w.canonical(dict(files={'results/agensh/network_behavior32/main-v3/main_manifest.json':w.digest(rb)}));freeze=w.digest(fb)
            source={str(w.ROOT/'scripts/agensh_network_behavior32_v3'/n):w.sha(w.ROOT/'scripts/agensh_network_behavior32_v3'/n)
                    for n in ('analysis_primary.py','analysis_describe.py','analysis_extract.py','environment_features.py','main_audit.py','audit_calibration.py')}
            source[str(Path(d.__file__).resolve())]=w.sha(d.__file__)
            pin=dict(source_sha256=source,environment={});core=w.digest(w.canonical(dict(files=source,environment={})));pin['fingerprint']=core
            with patch.object(w,'FREEZE',freeze),patch.object(d,'FREEZE',freeze),patch.object(w,'CORE',core),patch.object(w,'REGISTERED_EPISODES',len(cs)),patch.object(w,'REGISTERED_BASES',15):
                ex=extractor();c=cs[1];study,features,item,attempt=accepted_fixture(root,c,ex)
                home=features/item['path'];cache=json.loads((home/'manifest.json').read_text())
                for name,rr in [('episodes',[episode(c)]),('agents',seats(c)),('publications',[])]:
                    text=io.StringIO();writer=csv.DictWriter(text,fieldnames=list(rr[0]) if rr else ['case_id']);writer.writeheader();writer.writerows(rr)
                    (home/(name+'.csv.gz')).write_bytes(gzip.compress(text.getvalue().encode(),mtime=0))
                    cache['outputs'][name+'.csv.gz']=w.sha(home/(name+'.csv.gz'));cache['counts'][name]=len(rr)
                (home/'manifest.json').write_text(json.dumps(cache));item['reuse_hint']['manifest_sha256']=w.sha(home/'manifest.json');item['reuse_hint']['cache_stamps']=ex._cache_stamps(home,cache)
                (study/'freeze.json').write_bytes(fb);(study/'main_manifest.json').write_bytes(rb)
                index=dict(execution_freeze=freeze,analysis_source_fingerprint=core,data_cohort='formal_main',scientific_data=True,cases=[item])
                context=dict(study=study,features=features,cases=cs,index=index,cutoff=50,registry_bytes=rb,freeze_bytes=fb,index_bytes=w.canonical(index),
                             core_source_bytes=w.canonical(pin),source_hashes=source,extractor=ex,code=ex._code_binding())
                with patch.object(d,'captured_support',return_value=context):meta=w.capture(root/'snapshot',study)
                self.assertEqual(meta['completed_episodes'],1)
                self.assertEqual(meta['all_agent_seats'],32)
                self.assertFalse(meta['input_cohort_complete']);self.assertEqual(meta['input_completed_episodes'],1)
                self.assertEqual(meta['input_registered_episodes'],len(cs))
                proof=w.replay(root/'snapshot',root/'replay');self.assertTrue(proof['passed'])
                self.assertEqual(proof['m1_whole_trajectory_episodes'],1)
                self.assertEqual(proof['density_five_arm_blocks'],0)
                (root/'snapshot/inputs/agents.csv').write_text('changed')
                with self.assertRaisesRegex(ValueError,'Copied snapshot changed'):w.replay(root/'snapshot',root/'replay2')

    def test_offline_replay_refuses_corrupt_marker_before_source_loading(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/'manifest.json').write_text(json.dumps(dict(analysis='forged',schema_version=2)))
            with self.assertRaisesRegex(ValueError,'Wrong interim'):w.replay(root,root/'out')


if __name__=='__main__':unittest.main()
