"""Cross-reference recovery must remain bounded and preserve delivery checks."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import build_paper as paper

GEOMETRY='LAYOUT-COLUMN-WIDTH=219.09pt\nLAYOUT-TEXT-WIDTH=455.24pt\n'
RERUN='LaTeX Warning: Label(s) may have changed. Rerun to get cross-references right.\n'


class CompilePasses(unittest.TestCase):
    def compile(self, messages):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        out=Path(temp.name);logs=out/'build-logs';logs.mkdir();calls=[]
        def run(command,cwd,log,env):
            calls.append(command[0]);log.write_text('captured command output')
            if command[0]=='pdflatex':
                number=calls.count('pdflatex')
                (out/'paper.log').write_text(GEOMETRY+messages[min(number-1,len(messages)-1)])
            return ''
        return out,logs,calls,run

    def test_fourth_pass_resolves_actual_kind_of_float_reference_warning(self):
        out,logs,calls,run=self.compile([RERUN,RERUN,RERUN,''])
        with patch.object(paper,'run',side_effect=run):
            self.assertEqual(paper.compile_tex(out,logs,{}),4)
        self.assertEqual(calls.count('bibtex'),1)
        self.assertEqual(len(list(logs.glob('latex-*.txt'))),4)
        self.assertEqual(paper.inspect_log(out/'paper.log')['unresolved_references'],[])

    def test_stable_document_does_not_receive_unneeded_extra_pass(self):
        out,logs,calls,run=self.compile([''])
        with patch.object(paper,'run',side_effect=run):
            self.assertEqual(paper.compile_tex(out,logs,{}),3)
        self.assertEqual(calls.count('pdflatex'),3)

    def test_oscillating_labels_stop_with_all_logs_retained(self):
        out,logs,calls,run=self.compile([RERUN])
        with patch.object(paper,'run',side_effect=run):
            with self.assertRaisesRegex(ValueError,'did not stabilize after 5 passes'):
                paper.compile_tex(out,logs,{})
        self.assertEqual(calls.count('pdflatex'),5)
        self.assertEqual(len(list(logs.glob('latex-*.txt'))),5)

    def test_additional_pass_does_not_hide_undefined_or_overfull_content(self):
        for remaining,expected in [('LaTeX Warning: Reference x undefined.\n','Unresolved'),
                                   ('Overfull \\hbox (1.0pt too wide)\n','Overfull')]:
            with self.subTest(remaining=remaining):
                out,logs,calls,run=self.compile([RERUN,RERUN,RERUN,remaining])
                with patch.object(paper,'run',side_effect=run):
                    self.assertEqual(paper.compile_tex(out,logs,{}),4)
                with self.assertRaisesRegex(ValueError,expected):paper.inspect_log(out/'paper.log')


if __name__=='__main__':unittest.main()
