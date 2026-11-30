"""Cost evidence cannot disappear or turn missing delivery into fast delivery."""
import json
from pathlib import Path
import tempfile
import unittest

import build_paper as b


class CostPaperGates(unittest.TestCase):
    def texts(self):
        return {
            'defense.tex': '\n'.join(r'\paperfigure{cost_'+c+r'}{Costs}{fig:'+c+'}' for c in ('core_m0','core_m1')),
            'appendix_results.tex': r'\paperfigure{cost_stress_m8}{Costs}{fig:stress}'+'\n'+
                '\n'.join(r'\costtable{'+c+r'}{Conditional timing and usage support}{tab:'+c+'}' for c in b.COST_COHORTS),
        }

    def test_complete_cost_layout_keeps_stress_and_conditional_tables(self):
        b.cost_content_gate(self.texts(),dict.fromkeys('cost_'+c for c in b.COST_COHORTS))

    def test_clean_cost_cannot_be_hidden_in_appendix_or_comment(self):
        for prefix in ('', '% '):
            with self.subTest(prefix=prefix):
                texts=self.texts();line=texts['defense.tex'].splitlines()[0]
                texts['defense.tex']=texts['defense.tex'].replace(line,prefix+line if prefix else '')
                texts['appendix_results.tex']+='\n'+line
                with self.assertRaisesRegex(ValueError,'both clean and attacked'):
                    b.cost_content_gate(texts,dict.fromkeys('cost_'+c for c in b.COST_COHORTS))

    def test_stress_support_must_be_in_actual_report(self):
        texts=self.texts();texts['appendix_results.tex']='\n'.join(texts['appendix_results.tex'].splitlines()[1:])
        with self.assertRaisesRegex(ValueError,'stress cost figure'):
            b.cost_content_gate(texts,dict.fromkeys('cost_'+c for c in b.COST_COHORTS))
        texts=self.texts();texts['appendix_results.tex']=texts['appendix_results.tex'].replace(r'\costtable{stress_m8}',r'% \costtable{stress_m8}')
        with self.assertRaisesRegex(ValueError,'conditional delivery and usage'):
            b.cost_content_gate(texts,dict.fromkeys('cost_'+c for c in b.COST_COHORTS))

    def proof(self):
        return dict(schema_version=1,analysis='descriptive_latency_inference_cost_figures',scientific_result=True,
                    engineering_preview=False,data_cohort='formal_main',cohort_complete=True,
                    registered_episodes=12060,completed_episodes=12060,all_agent_seats=385920,runtime_freezes=['frozen'])

    def test_engineering_or_partial_costs_refused(self):
        variants=[({'engineering_preview':True},'engineering preview'),
                  ({'completed_episodes':12059},'complete 12,060'),
                  ({'all_agent_seats':385888},'complete 12,060'),
                  ({'runtime_freezes':['other']},'different runtimes')]
        for change,error in variants:
            with self.subTest(change=change),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);proof=self.proof();proof.update(change)
                (root/'cost_figure_manifest.json').write_text(json.dumps(proof))
                with self.assertRaisesRegex(ValueError,error):b.cost_proof(root,{'runtime_freezes':['frozen']})

    def test_costs_cannot_use_a_different_feature_corpus(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);feature=root/'features_manifest.json';feature.write_text('{}')
            output=root/'support.csv';output.write_text('not empirical data\n')
            proof=self.proof();proof.update(source_sha256={str(feature):b.sha(feature)},
                output_sha256={output.name:b.sha(output)},features_manifest={'path':str(feature),'sha256':b.sha(feature)})
            (root/'cost_figure_manifest.json').write_text(json.dumps(proof))
            with self.assertRaisesRegex(ValueError,'identical feature corpus'):
                b.cost_proof(root,{'runtime_freezes':['frozen'],'source_sha256':{str(feature):'different'}})

    def support(self):
        return {'rows':[dict(cohort='core_m0',method=method,first_delivery_latency_episode_n='0',
                            first_delivery_latency_base_n='0',first_delivery_latency_seconds_mean='',
                            usage_complete_episode_n='700',used_episodes='720') for method in b.COST_METHODS]}

    def test_undelivered_cases_are_not_zero_second_deliveries(self):
        support=self.support();table=b.cost_table(support,'core_m0')
        self.assertIn('None & -- & 0/0 & 700/720',table)
        self.assertIn('Non-deliveries remain',table)
        support['rows'][0]['first_delivery_latency_seconds_mean']='0'
        with self.assertRaisesRegex(ValueError,'must be missing'):b.cost_table(support,'core_m0')

    def test_conditional_latency_retains_episode_and_base_support(self):
        support=self.support();support['rows'][0].update(first_delivery_latency_episode_n='7',
            first_delivery_latency_base_n='5',first_delivery_latency_seconds_mean='62.25')
        self.assertIn('None & 62.2 & 7/5 & 700/720',b.cost_table(support,'core_m0'))
        support['rows'][0]['first_delivery_latency_seconds_mean']='nan'
        with self.assertRaisesRegex(ValueError,'Invalid first-delivery'):b.cost_table(support,'core_m0')

    def test_conditional_latency_cannot_have_impossible_repetition_support(self):
        support=self.support();support['rows'][0].update(first_delivery_latency_episode_n='7',
            first_delivery_latency_base_n='3',first_delivery_latency_seconds_mean='62.25')
        with self.assertRaisesRegex(ValueError,'two-repetition base support'):b.cost_table(support,'core_m0')

    def test_cost_names_cannot_overwrite_existing_figures(self):
        with self.assertRaisesRegex(ValueError,'Duplicate figure'):
            b.merge_figure_pools(Path('a'),{'cost_core_m0':{}},Path('b'),{},cost_root=Path('c'),cost_figures={'cost_core_m0':{}})


if __name__=='__main__':unittest.main()
