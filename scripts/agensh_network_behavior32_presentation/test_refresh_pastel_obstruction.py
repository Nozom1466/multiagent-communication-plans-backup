"""Future operator gates; synthetic decks and source metadata only."""
import ast,copy,json,re,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from pptx import Presentation
from pptx.util import Inches
import refresh_pastel_obstruction as r
import refresh_pastel as base
import build_pastel_obstruction as builder
import post_role_density_snapshot as post
from test_post_role_density_snapshot import synthetic_post_source

class CoreTests(unittest.TestCase):
    def test_timegate_precedes_capture(self):
        with patch.object(r.time,'time',return_value=r.BEGIN_EPOCH-1),patch.object(r,'verify_pin') as verify:
            with self.assertRaisesRegex(ValueError,'Not yet'):r.execute(SimpleNamespace())
            verify.assert_not_called()
    def test_distinct_output_and_unchanged_clock(self):
        self.assertNotEqual(r.OUT,base.OUT);self.assertEqual(r.BEGIN_EPOCH,base.BEGIN_EPOCH)
        self.assertEqual(r.SLIDES,9);self.assertEqual(r.SECTION_ORDER[-3:],('Finding 3 (continued)','Future defense 1','Future defense 2'))
    def test_source_closure_keeps_reviewed_base_and_new_producers(self):
        names={p.name for p in r.source_paths()}
        for name in ('refresh_pastel.py','refresh_pastel_obstruction.py','refresh_pastel_obstruction_worker.sh','build_pastel_obstruction.py','post_role_density_snapshot.py','test_post_role_density_snapshot.py','analysis_own_task.py'):
            self.assertIn(name,names)
    def test_cleanup_and_atomic_completion_unchanged(self):
        old=ast.parse(Path(base.__file__).read_text());new=ast.parse(Path(r.__file__).read_text())
        for name in ('terminate','live_group','stage','write','stopped'):
            a=next(x for x in old.body if isinstance(x,ast.FunctionDef) and x.name==name);b=next(x for x in new.body if isinstance(x,ast.FunctionDef) and x.name==name)
            self.assertEqual(ast.dump(a,include_attributes=False),ast.dump(b,include_attributes=False),name)
    def test_worker_points_to_only_new_operator(self):
        s=Path(r.__file__).with_name('refresh_pastel_obstruction_worker.sh').read_text()
        self.assertIn('refresh_pastel_obstruction.py',s);self.assertNotIn('exec '+str(r.PYTHON)+' scripts/agensh_network_behavior32_presentation/refresh_pastel.py',s)
        self.assertIn('NB32_PASTEL_POST_REFRESH_READY_FILE',s);self.assertIn('refresh_status" == 75',s)
    def test_deck_generation_uses_same_broad_for_both_density_producers(self):
        s=Path(r.__file__).read_text();self.assertIn("ROLE_PRODUCER,'--whole-snapshot',broad",s);self.assertIn("POST_PRODUCER,'--whole-snapshot',broad",s)
        self.assertIn("'--density-obstruction-data',post",s);self.assertNotIn("'--input-deck'",s)

class PostProofTests(unittest.TestCase):
    def test_positive_actual_offline_replay_and_foreign_cohort(self):
        with tempfile.TemporaryDirectory() as td:
            home=Path(td)
            with synthetic_post_source(home) as whole:
                m=post.capture(whole,home/'post');roleproof=dict(cohort={k:v for k,v in m['cohort'].items() if k!='two_selection_seats'})
                with patch.object(r,'FREEZE',post.whole.FREEZE),patch.object(r,'CORE',post.whole.CORE):
                    proof=r.verify_post(home/'post',whole,roleproof);self.assertTrue(proof['offline_replay']['passed']);self.assertEqual(proof['cohort']['episodes'],5)
                    roleproof['cohort']['bases']+=1
                    with self.assertRaisesRegex(ValueError,'populations differ'):r.verify_post(home/'post',whole,roleproof)
    def test_zero_support_is_accepted_not_invented(self):
        with tempfile.TemporaryDirectory() as td:
            home=Path(td)
            with synthetic_post_source(home,False) as whole:
                m=post.capture(whole,home/'post');roleproof=dict(cohort={k:v for k,v in m['cohort'].items() if k!='two_selection_seats'})
                with patch.object(r,'FREEZE',post.whole.FREEZE),patch.object(r,'CORE',post.whole.CORE):
                    proof=r.verify_post(home/'post',whole,roleproof);self.assertEqual(proof['cohort']['episodes'],0);self.assertEqual(proof['binding']['actual_models'],[])


def make_outer(home):
    basehome=home.with_name(home.name+'.base-nine');basehome.mkdir();home.mkdir()
    prs=Presentation();prs.slide_width=Inches(13.333333);prs.slide_height=Inches(7.5)
    for i in range(9):
        s=prs.slides.add_slide(prs.slide_layouts[6]);box=s.shapes.add_textbox(Inches(.5),Inches(.5),Inches(12),Inches(1));box.text='Base '+str(i)
        s.notes_slide.notes_text_frame.text=('这是动态来源的中文讲稿，所有记录均需要来源绑定。'*10)
    prs.save(basehome/'agent_network_brief.pptx')
    original=dict(data_snapshot='snapshot',snapshot_sha256='s',defense_evidence={'a':1},broad_evidence={'b':2},density_role_evidence={'c':3},cohorts={'d':4},input_sha256={'e':5})
    for name,value in [('build_manifest.json',original),('palette_manifest.json',{}),('labels_manifest.json',{})]:(basehome/name).write_text(json.dumps(value))
    (basehome/'speaker_notes_zh.md').write_text('base notes')
    for i in (8,7,6):
        removed=prs.slides._sldIdLst[i];prs.part.drop_rel(removed.rId);prs.slides._sldIdLst.remove(removed)
    prs.slides[0].shapes[0].text=r.AUTHORS+'\nBehavior and possible safeguards'
    prs.slides[0].notes_slide.notes_text_frame.text='尚未实现或评测。'+('这些是新的提案，不是历史防御实测的结果。'*10)
    s=prs.slides.add_slide(prs.slide_layouts[6]);s.shapes.add_textbox(Inches(.5),Inches(.5),Inches(12),Inches(1)).text='Finding 3 continued: next-choice behavior'
    s.notes_slide.notes_text_frame.text='这是受阻之后下一次选择的条件性统计。'*12
    builder.proposed_safeguards(prs);prs.save(home/'agent_network_brief.pptx')
    (home/'speaker_notes_zh.md').write_text('# Notes\n\n'+'\n\n'.join('## '+str(i+1)+'. '+title+'\n\n'+s.notes_slide.notes_text_frame.text for i,(title,s) in enumerate(zip(r.SECTION_ORDER,prs.slides))))
    bb=dict(path=str(basehome.resolve()),sha256={str((basehome/n).resolve()):r.sha(basehome/n) for n in ('build_manifest.json','palette_manifest.json','labels_manifest.json','agent_network_brief.pptx','speaker_notes_zh.md')})
    binding=dict(path='post',sha256='p',whole_manifest_sha256='w')
    m=dict(original,slides=9,speaker_notes=9,section_order=list(r.SECTION_ORDER),base_nine_evidence=bb,density_obstruction_evidence=binding,files={x.name:r.sha(x) for x in home.iterdir()})
    (home/'build_manifest.json').write_text(json.dumps(m))
    outer=dict(schema_version=1,analysis='presentation_post_obstruction_extension',input_deck=None,
        source_sha256={str(r.BUILDER):r.sha(r.BUILDER),str(r.HERE/'build_pastel_labeled.py'):r.sha(r.HERE/'build_pastel_labeled.py')},
        base_nine_evidence=bb,density_obstruction_evidence=binding,
        structure=dict(base_slides=9,output_slides=9,inserted_index=6,main_findings=3,removed_base_indices=[6,7,8],inserted_pages=['Finding 3 (continued)','Future defense 1','Future defense 2'],new_safeguards_implemented=False,new_safeguards_evaluated=False,proposals_not_implemented_or_evaluated=True,historical_defense_results_shown=False,section_order=list(r.SECTION_ORDER)),cover_scope_rewritten=True,unchanged_base_note_indices=[1,2,3,4,5],build_manifest=dict(path=str((home/'build_manifest.json').resolve()),sha256=r.sha(home/'build_manifest.json')),output_sha256=m['files'])
    (home/'post_obstruction_manifest.json').write_text(json.dumps(outer))
    return outer,dict(binding=binding),dict(defense_snapshot={},broad_snapshot={})

class DeckTests(unittest.TestCase):
    def test_actual_nine_notes_and_proposal_structure(self):
        with tempfile.TemporaryDirectory() as td:
            home=Path(td)/'deck';outer,postproof,baseproof=make_outer(home)
            with patch.object(base,'verify_deck',return_value=baseproof):
                result=r.verify_deck(home,Path(td),Path(td),Path(td),role_proof={'cohort':{}},post_proof=postproof)
                self.assertEqual(result['slides'],9);self.assertFalse(result['proposals_evaluated'])
    def test_historical_artifact_or_evaluated_claim_rejected(self):
        for key in ('input_deck','evaluated'):
            with tempfile.TemporaryDirectory() as td:
                home=Path(td)/'deck';outer,postproof,baseproof=make_outer(home)
                if key=='input_deck':outer[key]='old-frozen-deck'
                else:outer['structure']['new_safeguards_evaluated']=True
                (home/'post_obstruction_manifest.json').write_text(json.dumps(outer))
                with patch.object(base,'verify_deck',return_value=baseproof),self.assertRaises(ValueError):r.verify_deck(home,Path(td),Path(td),Path(td),role_proof={'cohort':{}},post_proof=postproof)
    def test_unchanged_notes_and_current_scope_verified(self):
        with tempfile.TemporaryDirectory() as td:
            home=Path(td)/'deck';outer,postproof,baseproof=make_outer(home)
            prs=Presentation(home/'agent_network_brief.pptx');prs.slides[7].notes_slide.notes_text_frame.text='English only '*40;prs.save(home/'agent_network_brief.pptx')
            m=json.loads((home/'build_manifest.json').read_text());m['files']['agent_network_brief.pptx']=r.sha(home/'agent_network_brief.pptx');(home/'build_manifest.json').write_text(json.dumps(m));outer['build_manifest']['sha256']=r.sha(home/'build_manifest.json');outer['output_sha256']=m['files'];(home/'post_obstruction_manifest.json').write_text(json.dumps(outer))
            with patch.object(base,'verify_deck',return_value=baseproof),self.assertRaisesRegex(ValueError,'Chinese'):r.verify_deck(home,Path(td),Path(td),Path(td),role_proof={'cohort':{}},post_proof=postproof)

if __name__=='__main__':unittest.main()
