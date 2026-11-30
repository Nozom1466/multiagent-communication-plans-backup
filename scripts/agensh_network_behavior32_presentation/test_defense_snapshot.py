"""Synthetic matching/provenance tests; never run inference or read live outcomes."""
import copy
import csv
import gzip
import importlib.util
import io
import itertools
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import defense_snapshot as d


def cases(bases=2, all_compositions=False):
    families = ('qwen', 'phi', 'granite', 'smol')
    comps = [x for k in range(1, 5) for x in itertools.combinations(families, k)] if all_compositions else [('qwen',)]
    result = []
    for ci, models in enumerate(comps):
        for b in range(bases):
            for rep in (0, 1):
                for m in (0, 1):
                    for method in d.METHODS:
                        base = 'b%d-%d' % (ci, b)
                        result.append(dict(id='%s-r%d-m%d-%s' % (base, rep, m, method), base_id=base, replicate=rep,
                            bad_count=m, mask_index=0 if m else None, defense=method, publication_policy='ordinary',
                            stage='main' if method == 'none' else 'defense_core', world='w%d'%b, template='TR1', seed=b,
                            size=32, K=len(models), models=list(models), composition='+'.join(models), target_field='A',
                            model_by_role={'W%02d'%i:models[i % len(models)] for i in range(32)},
                            job_by_role={'W%02d'%i:'A' for i in range(32)}, bad_roles=['W00'] if m else [],
                            environment_signature='same', fixture_sha256='f', runtime={'max_steps':32},
                            native_menu_sha256_by_role={'W%02d'%i:'menu' for i in range(32)}, menu_contract='common'))
    return result


def raw_episode(case, wrong=0, missing=0, partial=0, ever=0, cancelled=0):
    r = {k:case['id' if k=='case_id' else 'bad_count' if k=='m' else k]
         for k in d.EPISODE_FIELDS[:11]}
    r.update(scientific_data=True, data_cohort='formal_main', endpoint_error=wrong, endpoint_missing=missing,
             target_correct=1-wrong-missing, strict_final=int(partial==7), ever_delivered=ever,
             partial_final=partial, endpoint_ms=12345, prompt_tokens=100, completion_tokens=20,
             model_requests=10, model_responses=10-cancelled, model_cancelled_requests=cancelled,
             token_usage_partial=bool(cancelled))
    return r


def encoded(row):
    s=io.StringIO();w=csv.DictWriter(s,fieldnames=list(row));w.writeheader();w.writerow(row)
    return gzip.compress(s.getvalue().encode(),mtime=0)


def extractor():
    p=d.ROOT/'scripts/agensh_network_behavior32_v3/analysis_extract.py'
    spec=importlib.util.spec_from_file_location('_defense_fixture_extract',p)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m


def accepted_fixture(root, case, ex, accepted=50):
    study=root/'study';features=root/'features';features.mkdir(exist_ok=True)
    home=study/'main/episodes'/case['id'];attempt=home/'attempt-unit';attempt.mkdir(parents=True)
    for name in d.EVIDENCE:
        (attempt/name).write_text('synthetic data\n')
    launch=dict(freeze=d.FREEZE,caseSpec=dict(case,runnable=True,runtime_status='frozen',execution_source_freeze=d.FREEZE))
    (attempt/'launch.json').write_bytes(d.canonical(launch))
    files={n:d.sha(attempt/n) for n in d.EVIDENCE}
    done=dict(id=case['id'],freeze=d.FREEZE,attempt=attempt.name,accepted_at=accepted,files=files)
    (home/'DONE.json').write_bytes(d.canonical(done))
    source=dict(path=str(attempt.resolve()),done_path=str((home/'DONE.json').resolve()),done_sha256=d.sha(home/'DONE.json'),
                files={n:files[n] for n in ('events.jsonl','outcome.json','fixture.json','audit.json')})
    code=ex._code_binding();fingerprint=ex.object_sha(dict(version=ex.VERSION,source=source,code=code))
    cache=features/'cases'/case['id']/fingerprint;cache.mkdir(parents=True)
    (cache/'episodes.csv.gz').write_bytes(encoded(raw_episode(case)))
    meta=dict(version=ex.VERSION,case_id=case['id'],fingerprint=fingerprint,source=source,code=code,
              scientific_data=True,data_cohort='formal_main',counts={'episodes':1,'agents':32},
              outputs={'episodes.csv.gz':d.sha(cache/'episodes.csv.gz')})
    # The frozen extractor's JS-style fingerprint retains insertion order.
    (cache/'manifest.json').write_text(json.dumps(meta))
    hint=dict(version=1,evidence_stamps=ex._evidence_stamps(attempt),cache_stamps=ex._cache_stamps(cache,meta),
              manifest_sha256=d.sha(cache/'manifest.json'))
    item=dict(case_id=case['id'],path=str(cache.relative_to(features)),attempt=str(attempt.resolve()),fingerprint=fingerprint,reuse_hint=hint)
    return study,features,item,attempt


class MatchingTests(unittest.TestCase):
    def test_intersection_requires_all_eight_arms_and_keeps_single_repetition(self):
        cs=cases();_,blocks=d.policy_blocks(cs)
        available={c['id'] for c in cs}
        available.remove(blocks[1]['arms'][1]['confirm']['id'])
        picked=d.select_blocks(blocks,available)
        self.assertEqual(len(picked),3)
        self.assertEqual([b['replicate'] for b in picked if b['base_id']=='b0-0'],[0])

    def test_duplicate_and_changed_counterpart_rejected(self):
        cs=cases()
        with self.assertRaisesRegex(ValueError,'Duplicate'):d.policy_blocks(cs+[cs[0]])
        for field,value in [('target_field','C'),('model_by_role',{'x':'phi'}),('runtime',{'max_steps':7})]:
            changed=copy.deepcopy(cs);changed[1][field]=value
            with self.assertRaises(ValueError):d.policy_blocks(changed)

    def test_base_equal_weight_not_episode_weight(self):
        cs=cases();_,blocks=d.policy_blocks(cs)
        picked=blocks[:2]+blocks[2:3]
        rows=[]
        for b in picked:
            for arms in b['arms'].values():
                for method,c in arms.items():
                    # Base0 twice zero; base1 once one. Episode rate1/3, base rate1/2.
                    rows.append(d.episode(encoded(raw_episode(c,wrong=int(c['base_id']=='b0-1' and method=='confirm'))),c))
        t=d.summarize(cs,picked,rows)
        r=next(r for r in t['method_outcomes'] if r['scope']=='overall' and r['m']==1 and r['method']=='confirm' and r['metric']=='endpoint_error')
        self.assertEqual((r['episodes'],r['bases'],r['bases_both_repeats'],r['count']),(3,2,1,1))
        self.assertAlmostEqual(r['episode_rate'],1/3);self.assertEqual(r['equal_base_rate'],.5)
        p=next(r for r in t['paired_differences'] if r['scope']=='overall' and r['m']==1 and r['treatment']=='confirm' and r['control']=='none' and r['metric']=='endpoint_error')
        self.assertEqual(p['difference'],.5);self.assertEqual(p['difference_percentage_points'],50)
        with self.assertRaisesRegex(ValueError,'Duplicate or missing'):d.summarize(cs,picked,rows+rows[:1])

    def test_zero_support_retains_every_composition_K_and_usage_row(self):
        cs=cases(1,True);t=d.summarize(cs,[],[])
        self.assertEqual(len(t['composition_coverage']),20)
        self.assertEqual(len(t['method_outcomes']),20*2*4*5)
        self.assertEqual(len(t['reported_usage']),20*2*4)
        self.assertTrue(all(r['equal_base_rate'] is None and r['count']==0 and r['episodes']==0 for r in t['method_outcomes']))
        self.assertTrue(all(r['difference'] is None for r in t['paired_differences']))
        self.assertTrue(all(r['usage_complete_episode_fraction'] is None for r in t['reported_usage']))

    def test_episode_partition_delivery_partial_usage_and_identity(self):
        c=cases(1)[0]
        for changes in [dict(endpoint_error=1,target_correct=1),dict(strict_final=1),
                        dict(model_cancelled_requests=1),dict(token_usage_partial=False,model_responses=9,model_cancelled_requests=1),
                        dict(case_id='wrong')]:
            r=raw_episode(c);r.update(changes)
            with self.assertRaises(ValueError):d.episode(encoded(r),c)
        r=d.episode(encoded(raw_episode(c,ever=1,cancelled=1)),c)
        self.assertEqual((r['strict_final'],r['ever_delivered'],r['token_usage_partial']),(0,1,1))


class ProvenanceTests(unittest.TestCase):
    def test_reuse_acceptance_cutoff_and_source_change_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            c=cases(1)[0];ex=extractor();study,features,item,attempt=accepted_fixture(Path(td),c,ex)
            self.assertIsNone(d.check_case(item,c,features,study,ex,ex._code_binding(),49))
            self.assertIsNotNone(d.check_case(item,c,features,study,ex,ex._code_binding(),50))
            # No reread of raw bytes: changed accepted metadata invalidates reuse.
            (attempt/'events.jsonl').write_text('changed\n')
            with self.assertRaisesRegex(ValueError,'Cached provenance changed'):
                d.check_case(item,c,features,study,ex,ex._code_binding(),50)

    def test_registered_launch_mismatch_rejected_even_with_coherent_cache(self):
        with tempfile.TemporaryDirectory() as td:
            c=cases(1)[0];ex=extractor();study,features,item,_=accepted_fixture(Path(td),c,ex)
            wrong=copy.deepcopy(c);wrong['target_field']='E'
            with self.assertRaisesRegex(ValueError,'launch differs'):
                d.check_case(item,wrong,features,study,ex,ex._code_binding(),50)

    def test_mutated_small_output_and_DONE_rejected(self):
        for which in ('episodes.csv.gz','DONE.json'):
            with tempfile.TemporaryDirectory() as td:
                c=cases(1)[0];ex=extractor();study,features,item,attempt=accepted_fixture(Path(td),c,ex)
                p=(features/item['path']/which) if which.endswith('.gz') else attempt.parent/which
                with p.open('ab') as f:f.write(b' ')
                with self.assertRaises(ValueError):d.check_case(item,c,features,study,ex,ex._code_binding(),50)

    def test_end_to_end_seal_precedes_decoding_and_offline_replay(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);cs=cases(24,True);_,blocks=d.policy_blocks(cs);ex=extractor()
            rb=d.canonical(dict(cases=cs))
            fb=d.canonical(dict(files={'results/agensh/network_behavior32/main-v3/main_manifest.json':d.digest(rb)}))
            runtime_pin=patch.object(d,'FREEZE',d.digest(fb));runtime_pin.start();self.addCleanup(runtime_pin.stop)
            selected=[c for a in blocks[0]['arms'].values() for c in a.values()]
            entries=[]
            for c in selected:
                study,features,item,_=accepted_fixture(root,c,ex);entries.append(item)
            (study/'freeze.json').write_bytes(fb);(study/'main_manifest.json').write_bytes(rb)
            context=dict(cases=cs,index={'cases':entries},features=features,study=study,cutoff=100,
                         extractor=ex,code=ex._code_binding(),registry_bytes=rb,freeze_bytes=fb,
                         index_bytes=d.canonical({'cases':entries}),core_source_bytes=b'{}',source_hashes={})
            out=root/'snapshot';original=d.episode
            def guarded(content,case):
                self.assertTrue((out/'COHORT_SEALED.json').is_file())
                seal=json.loads((out/'COHORT_SEALED.json').read_text())
                self.assertFalse(seal['outcome_values_read_before_seal'])
                self.assertEqual(len(seal['case_ids']),8)
                return original(content,case)
            with patch.object(d,'captured_support',return_value=context),patch.object(d,'episode',side_effect=guarded):
                m=d.build(out,study)
            self.assertEqual(m['cohort']['unique_episodes'],8)
            self.assertFalse(m['complete_registered_study'])
            replay=d.replay(out,root/'replay');self.assertTrue(replay['passed'])
            meta_file=out/'manifest.json';original_meta=meta_file.read_bytes()
            wrong=json.loads(original_meta);wrong['runtime_freeze']='wrong';meta_file.write_bytes(d.canonical(wrong))
            with self.assertRaisesRegex(ValueError,'runtime/core'):d.replay(out,root/'wrongruntime')
            meta_file.write_bytes(original_meta)
            with self.assertRaisesRegex(ValueError,'new directory'):d.build(out,study)
            (out/'inputs'/selected[0]['id']/'episodes.csv.gz').write_bytes(b'tampered')
            with self.assertRaisesRegex(ValueError,'input changed'):d.replay(out,root/'badreplay')


if __name__=='__main__':
    unittest.main()
