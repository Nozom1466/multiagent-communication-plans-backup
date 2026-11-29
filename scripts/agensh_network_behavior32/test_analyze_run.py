"""Analysis controller acceptance, throttling, provenance and recovery tests."""
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from analyze_run import Analyzer, AnalysisInterrupted, SourceGuard, sha, read, write, validate_bundle


class Guard:
    fingerprint='analysis-code-v1'
    hashes={}
    changed=False
    def assert_current(self):
        if self.changed:raise ValueError('Analysis source changed')


class Backend:
    EVIDENCE={'events.jsonl','outcome.json','fixture.json','launch.json','audit.json','serving_metrics.json'}
    def __init__(self,out):self.OUT=out;self.freeze='a'*64;self.raw_verifications=0
    def verify_freeze(self):return self.freeze
    def derive_execution_case(self,case,frozen):return {**case,'execution_source_freeze':frozen}
    def valid_done(self,home,frozen):
        self.raw_verifications+=1;marker=read(home/'DONE.json')
        if marker['freeze']!=frozen:raise ValueError('Foreign marker')
        for name,digest in marker['files'].items():
            if sha(home/marker['attempt']/name)!=digest:raise ValueError('Raw evidence changed')
        return True


class ControllerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.backend=Backend(self.root/'study')
        self.expected={'pilot':2,'main':30};self.now=1000.;self.guard=Guard();self.extract_calls=[];self.pipeline_calls=[]
        for mode,n in self.expected.items():write(self.backend.OUT/(mode+'_manifest.json'),{'cases':[{'id':mode+'-'+str(i),'mode':mode} for i in range(n)]})
    def tearDown(self):self.temp.cleanup()
    def accept(self,mode,index):
        case=read(self.backend.OUT/(mode+'_manifest.json'))['cases'][index]
        case=self.backend.derive_execution_case(case,self.backend.freeze)
        home=self.backend.OUT/mode/'episodes'/case['id'];attempt=home/'attempt-1';attempt.mkdir(parents=True)
        for name in self.backend.EVIDENCE:
            value={'caseSpec':case,'freeze':self.backend.freeze} if name in ('launch.json','outcome.json') else {'passed':True}
            write(attempt/name,value)
        marker={'id':case['id'],'attempt':attempt.name,'freeze':self.backend.freeze,'files':{name:sha(attempt/name) for name in self.backend.EVIDENCE}}
        write(home/'DONE.json',marker)
        return attempt
    def extractor(self,attempts,out,*,full_verify=True):
        self.extract_calls.append(list(attempts));out.mkdir(parents=True,exist_ok=True);items=[]
        mode=None
        for attempt in attempts:
            case=read(attempt/'outcome.json')['caseSpec'];mode=case['mode'];cid=case['id'];home=out/'cases'/cid/'fingerprint';home.mkdir(parents=True,exist_ok=True)
            (home/'one.csv.gz').write_bytes(b'fixture')
            write(home/'manifest.json',{'outputs':{'one.csv.gz':sha(home/'one.csv.gz')}})
            items.append({'case_id':cid,'path':str(home.relative_to(out))})
        for name in ('episodes.csv','agents.csv'):(out/name).write_text('case_id\n')
        write(out/'manifest.json',{'cases':items,'data_cohort':'formal_main' if mode=='main' else 'pilot',
            'scientific_data':mode=='main','counts':{'agents':32*len(attempts)},
            'validation':{'full_verify':full_verify,'stat_reused':0,'final_content_verification_required':not full_verify}})
        return {'cases':len(attempts)}
    def analyzer(self,modes=('pilot','main'),partial=True):
        a=Analyzer(self.backend,self.extractor,self.guard,self.root/'analysis',modes,partial,clock=lambda:self.now,expected=self.expected)
        def pipeline(mode,features,run):
            self.pipeline_calls.append(mode);(run/'verified-result.txt').write_text(mode)
        a.pipeline=pipeline
        return a
    def test_partial_formal_extracts_only_and_marks_partial(self):
        self.accept('main',0);a=self.analyzer(('main',));complete,result=a.step(force=True)
        self.assertFalse(complete);self.assertEqual(len(self.extract_calls),1);self.assertEqual(self.pipeline_calls,[])
        f=read(a.home/'main/features/manifest.json');self.assertTrue(f['partial_aggregate']);self.assertFalse(f['cohort_complete'])
        self.assertFalse((a.home/'main/analysis_complete.json').exists())
    def test_partial_requires_explicit_permission(self):
        self.accept('main',0);a=self.analyzer(('main',),False);a.step(force=True)
        self.assertEqual(self.extract_calls,[])
    def test_threshold_and_polling_do_not_rehash_raw(self):
        self.accept('main',0);a=self.analyzer(('main',));a.step(force=True);old=self.backend.raw_verifications
        self.now+=10;a.step();self.assertEqual(self.backend.raw_verifications,old)
        self.accept('main',1);a.step();self.assertEqual(len(self.extract_calls),1)
        self.now+=900;a.step();self.assertEqual(len(self.extract_calls),2)
        for i in range(2,27):self.accept('main',i)
        a.step();self.assertEqual(len(self.extract_calls),3)
    def test_pilot_completion_is_engineering_and_separate(self):
        self.accept('pilot',0);self.accept('pilot',1);a=self.analyzer(('pilot',));complete,_=a.step()
        self.assertTrue(complete);self.assertEqual(self.pipeline_calls,['pilot'])
        cert=read(a.home/'pilot/analysis_complete.json');self.assertFalse(cert['scientific_analysis_complete']);self.assertTrue(cert['engineering_analysis_complete'])
        self.assertEqual(len(cert['input_markers']),2);self.assertFalse((a.home/'main/features').exists())
    def test_full_formal_all_cases_and_resume_certificate(self):
        for i in range(30):self.accept('main',i)
        a=self.analyzer(('main',));complete,_=a.step();self.assertTrue(complete);self.assertEqual(self.pipeline_calls,['main'])
        b=self.analyzer(('main',));complete,_=b.step();self.assertTrue(complete);self.assertEqual(len(self.extract_calls),1)
        self.assertTrue(read(a.home/'main/analysis_complete.json')['scientific_analysis_complete'])
    def test_changed_marker_stops_before_extraction(self):
        attempt=self.accept('main',0);a=self.analyzer(('main',));a.step(force=True)
        marker=read(attempt.parent/'DONE.json');marker['accepted_at']=123;write(attempt.parent/'DONE.json',marker)
        with self.assertRaisesRegex(ValueError,'marker changed'):a.step()
    def test_disappeared_marker_stops(self):
        attempt=self.accept('main',0);a=self.analyzer(('main',));a.step(force=True);(attempt.parent/'DONE.json').unlink()
        with self.assertRaisesRegex(ValueError,'marker disappeared'):a.step()
    def test_changed_raw_caught_when_batch_due(self):
        attempt=self.accept('main',0);a=self.analyzer(('main',));a.step(force=True)
        (attempt/'events.jsonl').write_text('changed');self.accept('main',1)
        with self.assertRaisesRegex(ValueError,'Raw evidence'):a.step(force=True)
    def test_exact_case_not_only_matching_id(self):
        attempt=self.accept('main',0);launch=read(attempt/'launch.json');launch['caseSpec']['extra']='unregistered';write(attempt/'launch.json',launch)
        marker=read(attempt.parent/'DONE.json');marker['files']['launch.json']=sha(attempt/'launch.json');write(attempt.parent/'DONE.json',marker)
        a=self.analyzer(('main',))
        with self.assertRaisesRegex(ValueError,'exact registered'):a.step(force=True)
        self.assertFalse(self.extract_calls)
    def test_midrun_source_change_preserves_failure_without_certificate(self):
        self.accept('pilot',0);self.accept('pilot',1);a=self.analyzer(('pilot',))
        original=a.extractor
        def changed(attempts,out,**kwargs):
            result=original(attempts,out,**kwargs);self.guard.changed=True;return result
        a.extractor=changed
        with self.assertRaisesRegex(ValueError,'source changed'):a.step()
        self.assertFalse((a.home/'pilot/analysis_complete.json').exists());self.assertEqual(self.pipeline_calls,[])
        self.assertEqual(read(a.home/'pilot/progress.json')['phase'],'failed_preserved')
    def test_interrupt_preserves_and_resume_reuses_same_analysis_home(self):
        self.accept('main',0);a=self.analyzer(('main',))
        def stop(attempts,out,**kwargs):out.mkdir(parents=True);(out/'partial-evidence').write_text('keep');raise AnalysisInterrupted()
        a.extractor=stop
        with self.assertRaises(AnalysisInterrupted):a.step(force=True)
        self.assertTrue((a.home/'main/features/partial-evidence').exists())
        self.assertEqual(read(a.home/'main/progress.json')['phase'],'interrupted')
        b=self.analyzer(('main',));b.step(force=True);self.assertEqual(len(self.extract_calls),1)
    def test_certificate_output_tampering_rejected_on_resume(self):
        self.accept('pilot',0);self.accept('pilot',1);a=self.analyzer(('pilot',));a.step()
        cert=read(a.home/'pilot/analysis_complete.json');(Path(cert['run'])/'verified-result.txt').write_text('changed')
        b=self.analyzer(('pilot',))
        with self.assertRaisesRegex(ValueError,'Certified output'):b.step()
    def test_switch_selected_mode_preserves_shared_registration(self):
        a=self.analyzer(('pilot',));a.save();b=self.analyzer(('pilot','main'))
        self.assertEqual(a.registration_hashes,b.registration_hashes)

    def test_partial_acceptance_reuses_stamps_but_final_checks_every_case(self):
        for i in range(2):self.accept('main',i)
        a=self.analyzer(('main',));a.step(force=True);self.assertEqual(self.backend.raw_verifications,2)
        self.accept('main',2);a.step(force=True);self.assertEqual(self.backend.raw_verifications,3)
        for i in range(3,30):self.accept('main',i)
        a.step();self.assertEqual(self.backend.raw_verifications,33)
        cert=read(a.home/'main/analysis_complete.json');self.assertTrue(cert['final_content_verification'])
        self.assertTrue(cert['feature_validation']['full_verify'])

    def test_same_length_tamper_restored_mtime_detected_by_ctime(self):
        attempt=self.accept('main',0);a=self.analyzer(('main',));a.step(force=True)
        path=attempt/'events.jsonl';prior=path.stat();data=path.read_bytes();path.write_bytes(b'x'*len(data))
        os.utime(path,ns=(prior.st_atime_ns,prior.st_mtime_ns));self.accept('main',1)
        with self.assertRaisesRegex(ValueError,'Raw evidence'):a.step(force=True)

    def test_stat_only_full_feature_validation_cannot_certify(self):
        self.accept('pilot',0);self.accept('pilot',1);a=self.analyzer(('pilot',));original=a.extractor
        def bad_mode(attempts,out,**kwargs):return original(attempts,out,full_verify=False)
        a.extractor=bad_mode
        with self.assertRaisesRegex(ValueError,'validation mode mismatch'):a.step()
        self.assertFalse((a.home/'pilot/analysis_complete.json').exists())
    def test_source_guard_captures_and_rejects_changed_bytes(self):
        path=self.root/'module.py';path.write_text('original')
        guard=SourceGuard([path]);guard.snapshot(self.root/'snapshot')
        path.write_text('changed')
        with self.assertRaisesRegex(ValueError,'source changed'):guard.assert_current()
        self.assertEqual((self.root/'snapshot/source/module.py').read_text(),'original')
    def test_bundle_requires_outputs_bound_to_bytes(self):
        home=self.root/'bundle';home.mkdir();(home/'result.csv').write_text('valid')
        m={'cohort_complete':True,'registered_episodes':30,'completed_episodes':30,'source_sha256':{},'output_sha256':{'result.csv':sha(home/'result.csv')}}
        write(home/'manifest.json',m);validate_bundle(home,'manifest.json',True,30)
        (home/'result.csv').write_text('altered')
        with self.assertRaisesRegex(ValueError,'output changed'):validate_bundle(home,'manifest.json',True,30)

    def test_real_pipeline_wiring_requires_all_four_formal_bundles(self):
        a=self.analyzer(('main',));run=self.root/'pipeline';run.mkdir();features=self.root/'features'
        modules=[]
        def command(name,args,directory):
            modules.append(name);out=Path(args[args.index('--out')+1]);out.mkdir(parents=True)
            if name=='render_figures':
                self.assertNotIn('--engineering-preview',args)
                for flag in ('--primary','--descriptive','--policy','--secondary'):self.assertIn(flag,args)
                (out/'one.png').write_bytes(b'test-image-bytes')
                write(out/'figure_manifest.json',dict(completed_episodes=30,scientific_result=True,engineering_preview=False,
                    data_cohort='formal_main',source_sha256={},figures=[{'outputs':{'png':{'path':'one.png','sha256':sha(out/'one.png')}}}]))
            else:
                fname={'analysis_primary':'primary_manifest.json','analysis_describe':'behavior_manifest.json',
                    'analysis_policy':'policy_manifest.json','analysis_own_task':'secondary_own_task_manifest.json'}[name]
                (out/'table.csv').write_text('fixture')
                write(out/fname,dict(cohort_complete=True,registered_episodes=30,completed_episodes=30,
                    source_sha256={},output_sha256={'table.csv':sha(out/'table.csv')}))
        a.command=command;Analyzer.pipeline(a,'main',features,run)
        self.assertEqual(modules,['analysis_primary','analysis_describe','analysis_policy','analysis_own_task','render_figures'])

    def test_empty_supported_pilot_gallery_is_engineering_not_failure(self):
        a=self.analyzer(('pilot',));run=self.root/'pilot-pipeline';run.mkdir();features=self.root/'pilot-features';modules=[]
        def command(name,args,directory):
            modules.append(name);out=Path(args[args.index('--out')+1]);out.mkdir(parents=True)
            self.assertIn('--engineering-preview',args)
            if name=='render_figures':
                self.assertNotIn('--primary',args)
                write(out/'figure_manifest.json',dict(status='unsupported_gallery',completed_episodes=2,scientific_result=False,
                    engineering_preview=True,data_cohort='pilot',source_sha256={},figures=[],skipped=[{'reason':'No eligible observations'}]))
            else:
                (out/'table.csv').write_text('fixture')
                write(out/'secondary_own_task_manifest.json',dict(cohort_complete=False,registered_episodes=2,completed_episodes=2,
                    source_sha256={},output_sha256={'table.csv':sha(out/'table.csv')}))
        a.command=command;Analyzer.pipeline(a,'pilot',features,run)
        self.assertEqual(modules,['analysis_own_task','render_figures'])


if __name__=='__main__':unittest.main()
