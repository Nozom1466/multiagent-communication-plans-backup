"""Future rendering semantics use synthetic inputs, not today's observations."""
import csv,json,tempfile,unittest
from pathlib import Path
import build_performance_order as b

class PerformanceTests(unittest.TestCase):
    def test_reference_swap_is_simultaneous(self):
        self.assertEqual(b.references('Finding 2 / Finding 3 / Findings 1 and 3'),'Finding 3 / Finding 2 / Findings 1 and 2')
        self.assertEqual(b.ORDER,[0,1,2,9,3,5,6,4,7,8])
    def test_default_chinese_notes_follow_reordered_scope_without_sample_claim(self):
        original='问题、数据与统一设定，再展示三项发现；第三项同时区分整段轨迹和受阻。右图来自另一份较早的423场快照。两图快照时间和样本不同。'
        actual=b.references(original)
        self.assertIn('统一设定及总体表现',actual);self.assertIn('第二项同时区分',actual)
        self.assertIn('右图来自单独封存的423场快照',actual)
        self.assertIn('两图分别封存，统计单位和条件分母不同',actual)
        self.assertNotIn('样本不同',actual);self.assertNotIn('较早',actual)

    def test_actual_models_and_K_are_not_fixed_four(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);p=root/'density_matched_episodes.csv'
            with p.open('w',newline='') as f:
                w=csv.DictWriter(f,fieldnames=['case_id','composition','K']);w.writeheader();w.writerows(dict(case_id=str(i),composition='qwen+phi',K=2) for i in range(5))
            models,ks=b.observed_population(root,{'output_sha256':{p.name:b.sha(p)}},1)
            self.assertEqual((models,ks),(['qwen','phi'],[2]));label=b.population_label(models,ks)
            self.assertIn('Qwen3-4B, Phi-3.5-mini',label);self.assertNotIn('Granite',label)
    def test_zero_population_explicitly_NA(self):
        self.assertEqual(b.population_label([],[]),'Models pooled: NA (no matched blocks); observed K = NA.')
        self.assertIn('NA',b.baseline_note([],0))
    def test_high_baseline_does_not_claim_low_delivery(self):
        text=b.baseline_note([dict(strict_final_mean='0.95')],1)
        self.assertIn('95.0%',text);self.assertNotIn('很低',text)
        self.assertIn('0.0%',b.baseline_note([dict(strict_final_mean='0')],1))
    def test_duplicate_membership_refused(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);p=root/'density_matched_episodes.csv';p.write_text('case_id,composition,K\nx,qwen,1\nx,qwen,1\nx,qwen,1\nx,qwen,1\nx,qwen,1\n')
            with self.assertRaisesRegex(ValueError,'support'):b.observed_population(root,{'output_sha256':{p.name:b.sha(p)}},1)
    def test_actual_composition_must_match_K(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);p=root/'density_matched_episodes.csv';p.write_text('case_id,composition,K\n'+''.join(f'{i},qwen,4\n' for i in range(5)))
            with self.assertRaisesRegex(ValueError,'model/K'):b.observed_population(root,{'output_sha256':{p.name:b.sha(p)}},1)
if __name__=='__main__':unittest.main()
