"""Scientific-delivery and layout gates, without fabricating a paper."""
import json
from pathlib import Path
import tempfile
import unittest

import build_paper as b


class PaperGates(unittest.TestCase):
    def method_files(self,root):
        for name in b.METHOD_COMPONENTS:(root/name).write_text('Verified methods content.\n')

    def test_methods_only_does_not_require_or_generate_result_sections(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);self.method_files(root)
            names,_,_=b.lint_components(root,False)
            self.assertEqual(set(names),set(b.METHOD_COMPONENTS))
            self.assertFalse(any((root/name).exists() for name in b.RESULT_COMPONENTS))

    def test_missing_authored_results_refuse_final(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);self.method_files(root)
            with self.assertRaisesRegex(ValueError,'abstract.tex'):b.lint_components(root,True)

    def test_two_column_and_font_rules_cannot_be_overridden(self):
        for bad in (r'\onecolumn',r'\begin{table*}',r'\begin{figure*}',r'\resizebox{\columnwidth}{!}{X}',r'\tiny',r'\fontsize{7}{8}'):
            with self.subTest(bad=bad),tempfile.TemporaryDirectory() as td:
                root=Path(td);self.method_files(root);(root/'dataset_setting.tex').write_text(bad)
                with self.assertRaises(ValueError):b.lint_components(root,False)

    def test_engineering_figure_proof_cannot_become_final_paper(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/'figure_manifest.json').write_text(json.dumps({'scientific_result':False,'engineering_preview':True}))
            with self.assertRaisesRegex(ValueError,'not engineering'):b.figure_proof(p)

    def test_partial_formal_figure_proof_cannot_become_final_paper(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/'figure_manifest.json').write_text(json.dumps(dict(scientific_result=True,engineering_preview=False,
                data_cohort='formal_main',completed_episodes=79,registered_episodes=12060)))
            with self.assertRaisesRegex(ValueError,'12,060'):b.figure_proof(p)

    def test_missing_behavior_panels_or_unmatched_defense_table_refused(self):
        names={'action_mix_'+r+'_K'+str(k) for r in ('normal','bad') for k in range(1,5)}
        texts={'findings.tex':'\n'.join('\\paperfigure{'+n+'}{Caption}{fig:'+n+'}' for n in sorted(names)),
               'defense.tex':r'\defensetable{core_m1}{Caption}{tab:main}'}
        self.assertEqual(b.final_content_gate(texts,dict.fromkeys(names)),names)
        texts['findings.tex']=texts['findings.tex'].split('\n',1)[1]
        with self.assertRaisesRegex(ValueError,'both goal classes'):b.final_content_gate(texts,dict.fromkeys(names))

    def test_overfull_and_unresolved_reference_detection(self):
        geometry='LAYOUT-COLUMN-WIDTH=219.08624pt\nLAYOUT-TEXT-WIDTH=455.24411pt\n'
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'paper.log';p.write_text(geometry)
            self.assertAlmostEqual(b.inspect_log(p)['column_width_inches'],3.031495,places=5)
            p.write_text(geometry+'Overfull \\hbox (3.56pt too wide) in paragraph at lines 3--4\n')
            with self.assertRaisesRegex(ValueError,'Overfull'):b.inspect_log(p)
            p.write_text(geometry+'LaTeX Warning: Citation xyz undefined on input line 7.\n')
            with self.assertRaisesRegex(ValueError,'Unresolved'):b.inspect_log(p)

    def test_metadata_cannot_inject_latex(self):
        self.assertEqual(b.tex_escape('A&B_#%'),r'A\&B\_\#\%')
        self.assertIn(r'\textbackslash{}',b.tex_escape(r'\input{unrelated}'))


if __name__=='__main__':unittest.main()
