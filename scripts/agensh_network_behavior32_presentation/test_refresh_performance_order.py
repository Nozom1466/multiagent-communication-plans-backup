"""Synthetic end-to-end ten-page wrapper and authenticated-layer guard tests."""
import contextlib,csv,io,json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from pptx import Presentation
import build_performance_order as builder
import refresh_performance_order as r
from test_refresh_pastel_obstruction import make_outer


def csvfile(path,rows):
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)


def fixture(root,zero=False,high=False):
    whole=root/'whole';whole.mkdir();rows=[]
    for m in (0,1,2,4,8):
        error=m/20;rows.append(dict(scope='all',group='all',m=str(m),registered_bases='360',matched_bases='0' if zero else '1',matched_episode_blocks='0' if zero else '1',missing_bases='359',status='partial_matched_support',endpoint_error_mean='' if zero else str(error),endpoint_error_minus_m0='',endpoint_missing_mean='' if zero else '0',endpoint_missing_minus_m0='',target_correct_mean='' if zero else str(1-error),target_correct_minus_m0='',strict_final_mean='' if zero else ('0.95' if high else str(m/1000)),strict_final_minus_m0=''))
    csvfile(whole/'density_matched_summary.csv',rows)
    members=[dict(case_id='c'+str(m),composition='qwen+phi',K='2') for m in (0,1,2,4,8)]
    if zero:(whole/'density_matched_episodes.csv').write_text('case_id,composition,K\n')
    else:csvfile(whole/'density_matched_episodes.csv',members)
    (whole/'summary.json').write_text(json.dumps(dict(density_five_arm_blocks=0 if zero else 1,density_bases=0 if zero else 1)))
    wm=dict(output_sha256={p.name:r.sha(p) for p in whole.iterdir()});(whole/'manifest.json').write_text(json.dumps(wm))
    base=root/'nine';make_outer(base);meta=r.read(base/'build_manifest.json');meta['broad_evidence']=dict(path=str(whole/'manifest.json'),sha256=r.sha(whole/'manifest.json'));(base/'build_manifest.json').write_text(json.dumps(meta))
    proof=dict(deck=dict(path=str(base/'build_manifest.json'),sha256=r.sha(base/'build_manifest.json')))
    with contextlib.redirect_stdout(io.StringIO()):builder.run(base,whole,root/'ten')
    return whole,base,root/'ten',proof

class PerformanceTests(unittest.TestCase):
    def test_full_actual_wrapper_and_ten_notes(self):
        with tempfile.TemporaryDirectory() as td:
            whole,base,home,proof=fixture(Path(td))
            result=r.verify_ten(home,base,whole,proof)
            self.assertEqual(result['slides'],10);self.assertEqual(result['performance_evidence']['actual_models'],['qwen','phi'])
            self.assertEqual(result['section_order'][3],'Performance');self.assertFalse(result['notes_manually_overridden'])
    def test_base_nine_same_whole_path_and_hash_required_even_after_rebinding(self):
        for key,bad in (('path','/other/whole/manifest.json'),('sha256','0'*64)):
            with tempfile.TemporaryDirectory() as td:
                whole,base,home,proof=fixture(Path(td));m=r.read(base/'build_manifest.json')
                m['broad_evidence'][key]=bad;(base/'build_manifest.json').write_text(json.dumps(m))
                proof['deck']['sha256']=r.sha(base/'build_manifest.json')
                with self.assertRaisesRegex(ValueError,'whole snapshot path/hash'):r.verify_ten(home,base,whole,proof)
    def test_chinese_notes_reference_fix_matches_independent_builder_transform(self):
        original='问题、数据与统一设定，再展示；第三项同时区分整段轨迹和；右图来自另一份较早的423场；两图快照时间和样本不同。'
        self.assertEqual(r.renumber_references(original),builder.references(original))
        self.assertIn('第二项同时区分',r.renumber_references(original))
        self.assertNotIn('样本不同',r.renumber_references(original))

    def test_zero_support_has_NA_and_high_baseline_stays_actual(self):
        for zero,high in ((True,False),(False,True)):
            with tempfile.TemporaryDirectory() as td:
                whole,base,home,proof=fixture(Path(td),zero,high);result=r.verify_ten(home,base,whole,proof)
                self.assertEqual(result['performance_evidence']['matched_blocks'],0 if zero else 1)
                notes=Presentation(home/'agent_network_brief.pptx').slides[3].notes_slide.notes_text_frame.text
                self.assertIn('NA' if zero else '95.0%',notes);self.assertNotIn('本身的完整交付也很低',notes)
    def test_manual_override_refused_for_future(self):
        with tempfile.TemporaryDirectory() as td:
            whole,base,home,proof=fixture(Path(td));m=r.read(home/'performance_order_manifest.json');m['speaking_script_override']={'path':'fixed-manuscript'};(home/'performance_order_manifest.json').write_text(json.dumps(m))
            with self.assertRaisesRegex(ValueError,'manual override'):r.verify_ten(home,base,whole,proof)
    def test_foreign_performance_or_missing_model_binding_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            whole,base,home,proof=fixture(Path(td));m=r.read(home/'performance_order_manifest.json');m['performance_evidence']['actual_models']=['qwen','phi','granite','smol'];(home/'performance_order_manifest.json').write_text(json.dumps(m))
            with self.assertRaisesRegex(ValueError,'data/support'):r.verify_ten(home,base,whole,proof)
    def test_reordered_or_changed_notes_cannot_rehash_past_guard(self):
        with tempfile.TemporaryDirectory() as td:
            whole,base,home,proof=fixture(Path(td));ppt=home/'agent_network_brief.pptx';prs=Presentation(ppt);prs.slides[5].notes_slide.notes_text_frame.text+='错误的固定讲稿';prs.save(ppt)
            m=r.read(home/'build_manifest.json');o=r.read(home/'performance_order_manifest.json');m['files'][ppt.name]=r.sha(ppt);o['output_sha256'][ppt.name]=r.sha(ppt)
            (home/'build_manifest.json').write_text(json.dumps(m));o['build_manifest']['sha256']=r.sha(home/'build_manifest.json');(home/'performance_order_manifest.json').write_text(json.dumps(o))
            with self.assertRaisesRegex(ValueError,'notes differ'):r.verify_ten(home,base,whole,proof)
    def test_correct_missing_wrong_partition_and_zero_values(self):
        with tempfile.TemporaryDirectory() as td:
            whole,base,home,proof=fixture(Path(td));rows=r.performance_rows(whole);self.assertEqual(len(rows),5)
            rows[0]['target_correct_mean']='.1';csvfile(whole/'density_matched_summary.csv',rows);m=r.read(whole/'manifest.json');m['output_sha256']['density_matched_summary.csv']=r.sha(whole/'density_matched_summary.csv');(whole/'manifest.json').write_text(json.dumps(m))
            with self.assertRaisesRegex(ValueError,'values'):r.performance_rows(whole)

class IsolationTests(unittest.TestCase):
    def test_early_timegate_before_pin_and_capture(self):
        with patch.object(r.time,'time',return_value=r.base.BEGIN_EPOCH-1),patch.object(r,'verify_pin') as pin:
            with self.assertRaisesRegex(ValueError,'Not yet'):r.execute(SimpleNamespace())
            pin.assert_not_called()
    def test_old_operator_unchanged_and_separate_root(self):
        self.assertNotEqual(r.OUT,r.base.OUT)
        self.assertEqual(r.base.SLIDES,9);self.assertEqual(r.SLIDES,10)
        self.assertEqual(r.base.BEGIN_EPOCH,1796122800)
        self.assertIs(r.Interrupted,r.base.Interrupted)
    def test_pin_closure_includes_original53_and_new6(self):
        old=set(r.base.source_paths());new=set(r.source_paths());self.assertTrue(old<=new)
        self.assertEqual(len(new-old),6)
        self.assertIn(r.HERE/'test_build_performance_order.py',new)
    def test_worker_uses_reviewed_handshake_and_only_new_entrypoint(self):
        text=(r.HERE/'refresh_performance_order_worker.sh').read_text()
        self.assertIn('refresh_performance_order.py',text);self.assertIn('NB32_PASTEL_POST_REFRESH_READY_FILE',text)
        self.assertIn('refresh_status" == 75',text);self.assertIn('scontrol requeue "$SLURM_JOB_ID"',text)
    def test_actual_pdf_page_gate(self):
        import fitz
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'deck.pdf';pdf=fitz.open()
            for i in range(10):page=pdf.new_page();page.insert_text((30,40),'Synthetic independent rendered page number '+str(i))
            pdf.save(p);pdf.close();self.assertEqual(r.verify_pdf(p)['pages'],10)
            pdf=fitz.open(p);pdf.delete_page(9);q=Path(td)/'nine.pdf';pdf.save(q);pdf.close()
            with self.assertRaisesRegex(ValueError,'ten pages'):r.verify_pdf(q)
if __name__=='__main__':unittest.main()
