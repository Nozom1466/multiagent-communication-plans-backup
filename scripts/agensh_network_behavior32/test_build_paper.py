"""Scientific-delivery and layout gates, without fabricating a paper."""
import json
import csv
import gzip
from copy import deepcopy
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
        texts['findings.tex']+=r'\owntasksupport{first_current}{Actual support}{tab:own}\environmenttable{paths}{Actual support}{tab:env}'
        own,env=self.support()
        self.assertEqual(b.final_content_gate(texts,dict.fromkeys(names),own,env),names)
        texts['findings.tex']=texts['findings.tex'].split('\n',1)[1]
        with self.assertRaisesRegex(ValueError,'both goal classes'):b.final_content_gate(texts,dict.fromkeys(names),own,env)

    def support(self,chosen=0,wrong=0,exposed=0):
        own={'aggregate':{(selection,goal,k):dict(observed_agent_episodes=8,event_seats=chosen,no_event_seats=8-chosen,
            chosen_action_n=chosen,event_without_selected_action_n=0) for selection in ('first_observed','first_current') for goal in b.GOALS for k in range(1,5)}}
        env={'aggregate':{(goal,k):dict(agent_episodes=8,wrong_target_versions_authored=wrong,
            wrong_target_version_reader_pairs=exposed,first_wrong_inputs=exposed,chosen_next_actions=exposed) for goal in b.GOALS for k in range(1,5)}}
        return own,env

    def base_texts(self):
        names={'action_mix_'+goal+'_K'+str(k) for goal in b.GOALS for k in range(1,5)}
        return {'findings.tex':'\n'.join('\\paperfigure{'+name+'}{Caption}{fig:'+name+'}' for name in names),
            'defense.tex':r'\defensetable{core_m1}{Caption}{tab:defense}'},names

    def test_final_requires_both_actual_question_evidence_types(self):
        texts,names=self.base_texts();own,env=self.support()
        with self.assertRaisesRegex(ValueError,'verified own-task'):b.final_content_gate(texts,dict.fromkeys(names))
        with self.assertRaisesRegex(ValueError,'own-task support'):b.final_content_gate(texts,dict.fromkeys(names),own,env)
        texts['findings.tex']+=r'\owntasksupport{first_current}{Support}{tab:own}'
        with self.assertRaisesRegex(ValueError,'environment-path support'):b.final_content_gate(texts,dict.fromkeys(names),own,env)
        texts['findings.tex']+=r'\environmenttable{paths}{Zero actual support}{tab:env}'
        self.assertEqual(b.final_content_gate(texts,dict.fromkeys(names),own,env),names)

    def test_nonzero_obstruction_requires_both_goal_panels(self):
        texts,names=self.base_texts();own,env=self.support(chosen=2)
        texts['findings.tex']+=r'\owntasksupport{first_current}{Support}{tab:own}\environmenttable{paths}{Support}{tab:env}'
        panels={'own_task_first_current_'+goal+'_K'+str(k) for goal in b.GOALS for k in range(1,5)}
        with self.assertRaisesRegex(ValueError,'Own-task panels'):b.final_content_gate(texts,dict.fromkeys(names|panels),own,env)
        texts['appendix_results.tex']='\n'.join('\\paperfigure{'+name+'}{Observed choices}{fig:'+name+'}' for name in panels)
        with self.assertRaisesRegex(ValueError,'in main findings.tex'):b.final_content_gate(texts,dict.fromkeys(names|panels),own,env)
        for goal,k in [('normal',2),('bad',4)]:
            texts['findings.tex']+='\\paperfigure{own_task_first_current_'+goal+'_K'+str(k)+'}{Observed choices}{fig:main-'+goal+'}'
        self.assertEqual(b.final_content_gate(texts,dict.fromkeys(names|panels),own,env),names|panels)

    def test_appendix_only_own_task_support_cannot_bypass_main_question(self):
        texts,names=self.base_texts();own,env=self.support()
        texts['findings.tex']+=r'\environmenttable{paths}{Support}{tab:env}'
        texts['appendix_results.tex']=r'\owntasksupport{first_current}{Zero support}{tab:own}'
        with self.assertRaisesRegex(ValueError,'Main findings.tex must itself'):b.final_content_gate(texts,dict.fromkeys(names),own,env)
        texts['findings.tex']+='\n% '+r'\owntasksupport{first_current}{Comment only}{tab:own-main}'
        with self.assertRaisesRegex(ValueError,'Main findings.tex must itself'):b.final_content_gate(texts,dict.fromkeys(names),own,env)

    def test_main_supported_goal_panel_must_match_its_table_selection(self):
        texts,names=self.base_texts();own,env=self.support(chosen=2)
        texts['findings.tex']+=r'\owntasksupport{first_current}{Support}{tab:own}\environmenttable{paths}{Support}{tab:env}'
        current={'own_task_first_current_'+g+'_K'+str(k) for g in b.GOALS for k in range(1,5)}
        observed={'own_task_first_observed_'+g+'_K2' for g in b.GOALS}
        texts['appendix_results.tex']='\n'.join('\\paperfigure{'+n+'}{Current}{fig:'+n+'}' for n in current)
        texts['findings.tex']+='\n'+'\n'.join('\\paperfigure{'+n+'}{Observed}{fig:'+n+'}' for n in observed)
        with self.assertRaisesRegex(ValueError,'matching its support-table selection'):
            b.final_content_gate(texts,dict.fromkeys(names|current|observed),own,env)

    def test_zero_support_needs_no_fake_panel_and_nonzero_k_need_not_be_one(self):
        texts,names=self.base_texts();own,env=self.support()
        texts['findings.tex']+=r'\owntasksupport{first_current}{Actual support}{tab:own}\environmenttable{paths}{Support}{tab:env}'
        # Normal responses exist only at K=3. Malicious events have no selected
        # response; they remain visible in the table without a fabricated bar.
        own['aggregate']['first_current','normal',3].update(event_seats=2,no_event_seats=6,chosen_action_n=2)
        own['aggregate']['first_current','bad',2].update(event_seats=1,no_event_seats=7,event_without_selected_action_n=1)
        panel='own_task_first_current_normal_K3'
        texts['findings.tex']+='\\paperfigure{'+panel+'}{Actual normal responses}{fig:normal}'
        self.assertEqual(b.final_content_gate(texts,dict.fromkeys(names|{panel}),own,env),names|{panel})

    def test_environment_reach_and_response_required_per_supported_goal(self):
        texts,names=self.base_texts();own,env=self.support(wrong=1,exposed=1)
        texts['findings.tex']+=r'\owntasksupport{first_current}{Support}{tab:own}\environmenttable{paths}{Support}{tab:env}'
        panels={'env_plot_record_reach_'+goal+'_to_normal' for goal in b.GOALS}|{'env_plot_next_actions_'+goal for goal in b.GOALS}
        with self.assertRaisesRegex(ValueError,'wrong-record reach'):b.final_content_gate(texts,dict.fromkeys(names|panels),own,env)
        texts['appendix_results.tex']='\n'.join('\\paperfigure{'+name+'}{Observed path}{fig:'+name+'}' for name in panels)
        self.assertEqual(b.final_content_gate(texts,dict.fromkeys(names|panels),own,env),names|panels)

    def test_comments_cannot_satisfy_evidence_gate(self):
        texts,names=self.base_texts();own,env=self.support()
        texts['findings.tex']+='\n% '+r'\owntasksupport{first_current}{Support}{tab:own}\environmenttable{paths}{Support}{tab:env}'
        with self.assertRaisesRegex(ValueError,'own-task support'):b.final_content_gate(texts,dict.fromkeys(names),own,env)

    def test_duplicate_figure_names_across_galleries_rejected(self):
        with self.assertRaisesRegex(ValueError,'Duplicate figure'):b.merge_figure_pools(Path('a'),{'same':{}},Path('b'),{'same':{}})

    def environment_fixture(self,root):
        feature=root/'features_manifest.json'
        feature.write_text(json.dumps(dict(data_cohort='formal_main',scientific_data=True,counts=dict(episodes=12060,agents=385920),
            validation=dict(full_verify=True,stat_reused=0),cases=[dict(case_id=str(i)) for i in range(12060)])))
        source={str(feature):b.sha(feature)};main=dict(runtime_freezes=['frozen'],source_sha256=source)
        support=[]
        for goal in b.GOALS:
            for model in b.MODELS:
                for k in range(1,5):support.append(dict(scope='main_m1_none_ordinary',goal_role=goal,actual_model=model,K=k,agent_episodes=8,
                    target_authorized_agent_episodes=2,wrong_target_versions_authored=0,wrong_target_version_reader_pairs=0,first_wrong_inputs=0,
                    first_wrong_current_present_inputs=0,first_wrong_stale_only_inputs=0,chosen_next_actions=0,no_choice_next_actions=0,
                    cancelled_next_requests=0,actual_target_corrections=0))
        for name in b.ENV_TABLES:
            with (root/name).open('w',newline='') as f:
                rows=support if name=='env_support.csv' else [dict(empty='explicit zero fixture')]
                writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
        for name in b.ENV_EVIDENCE:
            with gzip.open(root/name,'wt') as f:f.write('case_id\n')
        proof=dict(schema_version=1,analysis='typed_environment_paths',scientific_result=True,engineering_preview=False,data_cohort='formal_main',
            cohort_complete=True,registered_episodes=12060,completed_episodes=12060,all_agent_seats=385920,runtime_freezes=['frozen'],
            status='zero_observed_wrong_versions',features_manifest=dict(path=str(feature),sha256=b.sha(feature)),source_sha256=source,
            output_sha256={name:b.sha(root/name) for name in b.ENV_TABLES+b.ENV_EVIDENCE},figures=[])
        (root/'environment_figure_manifest.json').write_text(json.dumps(proof))
        return main,proof

    def test_zero_environment_support_is_reportable_without_fake_figures(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);main,_=self.environment_fixture(root)
            proof,figures,support=b.environment_proof(root,main)
            self.assertEqual(figures,{});self.assertEqual(len(support['rows']),32)
            self.assertIn('0 & 0 & 0 & 0',b.environment_table(support))

    def test_environment_proof_rejects_missing_evidence_and_changed_bytes(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);main,proof=self.environment_fixture(root)
            proof['output_sha256'].pop(b.ENV_EVIDENCE[0]);(root/'environment_figure_manifest.json').write_text(json.dumps(proof))
            with self.assertRaisesRegex(ValueError,'required support/evidence'):b.environment_proof(root,main)
            main,proof=self.environment_fixture(root);(root/'env_support.csv').write_text('changed')
            with self.assertRaisesRegex(ValueError,'Evidence output changed'):b.environment_proof(root,main)

    def test_environment_and_main_must_have_identical_feature_corpus_and_freeze(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);main,proof=self.environment_fixture(root);other=deepcopy(main);other['runtime_freezes']=['other']
            with self.assertRaisesRegex(ValueError,'different frozen'):b.environment_proof(root,other)
            other=deepcopy(main);other['source_sha256']={}
            with self.assertRaisesRegex(ValueError,'identical feature corpus'):b.environment_proof(root,other)

    def test_environment_partial_engineering_and_stat_only_proofs_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);main,proof=self.environment_fixture(root);proof['engineering_preview']=True
            (root/'environment_figure_manifest.json').write_text(json.dumps(proof))
            with self.assertRaisesRegex(ValueError,'engineering preview'):b.environment_proof(root,main)
            main,proof=self.environment_fixture(root);proof['completed_episodes']=80
            (root/'environment_figure_manifest.json').write_text(json.dumps(proof))
            with self.assertRaisesRegex(ValueError,'12,060'):b.environment_proof(root,main)
            main,proof=self.environment_fixture(root);feature=root/'features_manifest.json';m=json.loads(feature.read_text());m['validation']['full_verify']=False
            feature.write_text(json.dumps(m));proof['features_manifest']['sha256']=b.sha(feature);proof['source_sha256'][str(feature)]=b.sha(feature);main['source_sha256'][str(feature)]=b.sha(feature)
            (root/'environment_figure_manifest.json').write_text(json.dumps(proof))
            with self.assertRaisesRegex(ValueError,'full content verification'):b.environment_proof(root,main)

    def own_fixture(self,root):
        source=root/'source.py';source.write_text('test-only source binding')
        rows=[]
        for selection in ('first_observed','first_current'):
            for goal in b.GOALS:
                for model in b.MODELS:
                    for k in range(1,5):
                        row=dict(stage='main',m=1,defense='none',publication_policy='ordinary',selection=selection,
                            goal_role=goal,actual_model=model,K=k,planned_agent_episodes=8,observed_agent_episodes=8,
                            missing_agent_episodes=0,event_seats=0,no_event_seats=8,chosen_action_n=0,
                            event_without_selected_action_n=0,current_event_seats=0,stale_event_seats=0)
                        row.update({action+'_n':0 for action in b.CLASSES});rows.append(row)
        csv_path=root/'secondary_own_task_model_K.csv'
        with csv_path.open('w',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
        meta=dict(scientific_data=True,cohort_complete=True,registered_episodes=12060,completed_episodes=12060,
            source_sha256={str(source):b.sha(source)},output_sha256={csv_path.name:b.sha(csv_path)})
        manifest=root/'secondary_own_task_manifest.json';manifest.write_text(json.dumps(meta))
        return dict(source_sha256={str(manifest):b.sha(manifest)}),rows,meta

    def test_own_task_proof_keeps_zero_support_for_both_goal_classes(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);proof,_,_=self.own_fixture(root);support=b.own_task_proof(proof)
            self.assertEqual(len(support['rows']),64);self.assertEqual(len(support['aggregate']),16)
            table=b.own_task_table(support,'first_current')
            self.assertIn('N/1',table);self.assertIn('M/4',table);self.assertIn('32 & 0 & 32 & 0',table)

    def test_own_task_proof_rejects_dropped_goal_or_false_current_label(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);proof,rows,meta=self.own_fixture(root)
            csv_path=root/'secondary_own_task_model_K.csv';manifest=root/'secondary_own_task_manifest.json'
            def update(data):
                with csv_path.open('w',newline='') as f:
                    writer=csv.DictWriter(f,fieldnames=list(data[0]));writer.writeheader();writer.writerows(data)
                meta['output_sha256'][csv_path.name]=b.sha(csv_path);manifest.write_text(json.dumps(meta))
            update([r for r in rows if r['goal_role']=='normal'])
            with self.assertRaisesRegex(ValueError,'both goals'):b.own_task_proof(proof)
            first=next(r for r in rows if r['selection']=='first_current');first.update(event_seats=1,no_event_seats=7,
                chosen_action_n=1,stale_event_seats=1,wait_n=1)
            update(rows)
            with self.assertRaisesRegex(ValueError,'stale events'):b.own_task_proof(proof)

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
