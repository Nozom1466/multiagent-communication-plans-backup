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


class PostPaperGates(unittest.TestCase):
    """Temporary synthetic proof graphs, never research data or paper output."""
    def write_csv(self,path,rows):
        with path.open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

    def fixture(self,root,positive=False):
        own_rows=[]
        for selection,goal,model,k in b.product(b.POST_SELECTIONS,b.GOALS,b.MODELS,range(1,5)):
            n=int(positive and goal=='normal' and model=='qwen' and k==1)
            own_rows.append(dict(selection=selection,goal_role=goal,actual_model=model,K=k,observed_agent_episodes=8,
                event_seats=n,no_event_seats=8-n,chosen_action_n=n,event_without_selected_action_n=0,
                **{c+'_n':n if c=='direct' else 0 for c in b.CLASSES}))
        own=dict(rows=own_rows,aggregate={})
        for sel,goal,k in b.product(b.POST_SELECTIONS,b.GOALS,range(1,5)):
            rows=[r for r in own_rows if (r['selection'],r['goal_role'],r['K'])==(sel,goal,k)]
            own['aggregate'][sel,goal,k]={f:sum(r[f] for r in rows) for f in ('observed_agent_episodes','event_seats','no_event_seats','chosen_action_n','event_without_selected_action_n')}
        feature=root/'features.json';registry=root/'registration.json';analysis_home=root/'analysis';analysis_home.mkdir()
        ids=[str(i) for i in range(12060)]
        feature.write_text(json.dumps(dict(data_cohort='formal_main',scientific_data=True,counts=dict(episodes=12060,agents=385920),validation=dict(full_verify=True,stat_reused=0),cases=[dict(case_id=i) for i in ids])))
        registry.write_text(json.dumps(dict(cases=[dict(id=i,size=32) for i in ids])))
        common=dict(schema_version=1,scientific_result=True,engineering_preview=False,cohort_complete=True,data_cohort='formal_main',
            completed_episodes=12060,registered_episodes=12060,all_agent_seats=385920,anchor_views=771840,runtime_freezes=['frozen'],
            features_manifest=dict(path=str(feature),sha256=b.sha(feature)),registry_manifest=dict(path=str(registry),sha256=b.sha(registry)),selection_pooling=False)
        sources={str(feature):b.sha(feature),str(registry):b.sha(registry)}
        for name in b.POST_EVIDENCE:
            with gzip.open(analysis_home/name,'wt') as f:f.write('case_id\n')
        (analysis_home/'post_case_endpoints.csv').write_text('case_id\n')
        analysis=dict(**common,analysis='observed_post_obstruction_paths',selections=list(b.POST_SELECTIONS),case_ids=ids,
            validation=dict(full_content_verified=True,full_verify=True,stat_reused=0),endpoint_rows=12060,
            tables=dict(anchors=dict(rows=771840)),source_sha256=dict(sources),output_sha256={p.name:b.sha(p) for p in analysis_home.iterdir()})
        ap=analysis_home/'post_obstruction_manifest.json';ap.write_text(json.dumps(analysis))
        sources[str(ap)]=b.sha(ap)
        for name,h in analysis['output_sha256'].items():sources[str(analysis_home/name)]=h
        sources_rows=[]
        for sel,goal in b.product(b.POST_SELECTIONS,b.GOALS):
            for model,k in list(b.product(b.MODELS,range(1,5)))+[('all','all')]:
                members=[r for r in own_rows if r['selection']==sel and r['goal_role']==goal and (model=='all' or (r['actual_model']==model and r['K']==k))]
                for route in b.POST_ROUTES:
                    n=int(positive and goal=='normal' and route=='dm' and (model=='all' or (model=='qwen' and k==1)))
                    sources_rows.append(dict(selection=sel,source_goal_role=goal,source_model=model,K=k,route=route,
                        selected_actions=n,zero_reach_actions=0,other_reader_sum=2*n,
                        actions_with_record_mutation=0,**{'business_'+status+'_actions':0 for status in b.BUSINESS_OUTCOMES},
                        **{pf:sum(r[of] for r in members) for pf,of in [('roster_anchor_views','observed_agent_episodes'),('event_anchor_views','event_seats'),('selected_anchor_views','chosen_action_n'),('event_without_choice','event_without_selected_action_n')]}))
        readers=[]
        keys=list(b.product(b.POST_SELECTIONS,b.GOALS,b.MODELS,b.GOALS,b.MODELS,range(1,5),b.POST_ROUTES))
        keys+=list(b.product(b.POST_SELECTIONS,b.GOALS,('all',),b.GOALS,('all',),('all',),b.POST_ROUTES))
        for sel,goal,model,recipient,rm,k,route in keys:
            n=int(positive and goal=='normal' and route=='dm' and (model=='all' or (model==rm=='qwen' and k==1)))
            chosen=n if recipient=='normal' else 0;cancelled=n-chosen
            readers.append(dict(selection=sel,source_goal_role=goal,source_model=model,recipient_goal_role=recipient,recipient_model=rm,K=k,route=route,
                reader_inputs=n,**{c+'_n':chosen if c=='wait' else cancelled if c=='no_choice' else 0 for c in (*b.CLASSES,'no_choice')},
                cancelled_n=cancelled,superseded_response_n=0,no_response_n=0))
        support=[]
        for sel,goal in b.product(b.POST_SELECTIONS,b.GOALS):
            n=int(positive and goal=='normal')
            support.append(dict(selection=sel,source_goal_role=goal,roster_anchor_views=128,event_anchor_views=n,selected_anchor_views=n,event_without_choice=0,
                unplotted_selected_actions=0,route_selected_actions=n,zero_reach_actions=0,source_anchor_recipient_pairs=2*n,reader_chosen_responses=n,reader_no_choice_responses=n))
        for name,rows in zip(b.POST_TABLES,(support,sources_rows,readers)):self.write_csv(root/name,rows)
        figures=[]
        if positive:
            for name in ('post_plot_selected_action_reach','post_plot_reader_next_actions_normal','post_plot_reader_next_actions_bad'):
                outputs={}
                for ext in ('pdf','png','csv'):
                    p=root/(name+'.'+ext);p.write_text('unit-test artifact only');outputs[ext]=dict(path=p.name,sha256=b.sha(p))
                figures.append(dict(name=name,min_source_font_points=9,width_inches=3.3,outputs=outputs))
        proof=dict(**common,analysis='post_obstruction_action_products_and_peer_inputs',status='supported_gallery' if figures else 'unsupported_gallery',
            headline_scope=dict(stage='main',m=1,defense='none',publication_policy='ordinary',selection='first_current'),
            analysis_manifest=dict(path=str(ap),sha256=b.sha(ap)),source_sha256=sources,
            output_sha256={p.name:b.sha(p) for p in root.iterdir() if p.name in b.POST_TABLES or p.name.startswith('post_plot_')},
            full_model_K_data=dict(source='post_source_model_K.csv',readers='post_reader_model_K.csv'),support_table='post_plot_support.csv',figures=figures)
        pp=root/'post_obstruction_figure_manifest.json';pp.write_text(json.dumps(proof))
        return dict(runtime_freezes=['frozen'],source_sha256={str(feature):b.sha(feature),str(registry):b.sha(registry)}),own,proof

    def save(self,root,proof):
        (root/'post_obstruction_figure_manifest.json').write_text(json.dumps(proof))

    def test_post_proof_validates_full_chain_and_reconciles_four_support_rows(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);main,own,_=self.fixture(root,True)
            _,figures,support=b.post_obstruction_proof(root,main,own)
            self.assertEqual(len(support['rows']),4);self.assertEqual(len(support['required_main_figures']),3)
            self.assertEqual(support['aggregate']['first_current','normal']['source_anchor_recipient_pairs'],2)
            self.assertEqual(support['recipient_support']['first_current','bad'],1)
            self.assertIn('Obs/N',b.post_obstruction_table(support));self.assertIn('Cur/M',b.post_obstruction_table(support))
            self.assertEqual(len(figures),3)

    def test_post_zero_support_requires_no_fabricated_figure(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);main,own,_=self.fixture(root)
            _,figures,support=b.post_obstruction_proof(root,main,own)
            self.assertEqual(figures,{});self.assertEqual(support['required_main_figures'],set())
            texts={'findings.tex':r'\owntasksupport{first_current}{Support}{tab:own}\postobstructionsupport{paths}{Observed zero reach}{tab:post}'}
            self.assertEqual(b.post_content_gate(texts,figures,support,own),set())

    def test_post_partial_preview_wrong_freeze_or_corpus_refused(self):
        for mutation in ('preview','partial','views','freeze','corpus'):
            with self.subTest(mutation=mutation),tempfile.TemporaryDirectory() as td:
                root=Path(td);main,own,proof=self.fixture(root)
                if mutation=='preview':proof['engineering_preview']=True
                elif mutation=='partial':proof['completed_episodes']=80
                elif mutation=='views':proof['anchor_views']=385920
                elif mutation=='freeze':proof['runtime_freezes']=['other']
                else:main['source_sha256']={}
                self.save(root,proof)
                with self.assertRaises(ValueError):b.post_obstruction_proof(root,main,own)

    def test_post_exact_link_binding_and_bytes_are_mandatory(self):
        for mutation in ('missing','changed','unbound'):
            with self.subTest(mutation=mutation),tempfile.TemporaryDirectory() as td:
                root=Path(td);main,own,proof=self.fixture(root)
                path=root/'analysis'/b.POST_EVIDENCE[0]
                if mutation=='changed':path.write_text('changed evidence')
                elif mutation=='unbound':proof['source_sha256'].pop(str(path))
                else:
                    ap=root/'analysis/post_obstruction_manifest.json';m=json.loads(ap.read_text());m['output_sha256'].pop(path.name);ap.write_text(json.dumps(m))
                    proof['analysis_manifest']['sha256']=proof['source_sha256'][str(ap)]=b.sha(ap)
                self.save(root,proof)
                with self.assertRaises(ValueError):b.post_obstruction_proof(root,main,own)

    def test_compact_support_and_detailed_routes_cannot_disagree_with_own_task(self):
        for mutation in ('missing_goal','event_count','route_count','model_cell','reader_class'):
            with self.subTest(mutation=mutation),tempfile.TemporaryDirectory() as td:
                root=Path(td);main,own,proof=self.fixture(root,True)
                name='post_plot_support.csv' if mutation in ('missing_goal','event_count') else 'post_reader_model_K.csv' if mutation=='reader_class' else 'post_source_model_K.csv'
                path=root/name;rows=b.read_csv(path)
                if mutation=='missing_goal':rows=rows[:-1]
                elif mutation=='event_count':rows[0]['event_anchor_views']='9'
                elif mutation=='route_count':next(r for r in rows if r['selected_actions']=='1')['selected_actions']='0'
                elif mutation=='model_cell':rows=rows[:-1]
                else:next(r for r in rows if r['reader_inputs']=='1')['wait_n']='7'
                self.write_csv(path,rows);proof['output_sha256'][name]=b.sha(path);self.save(root,proof)
                with self.assertRaises(ValueError):b.post_obstruction_proof(root,main,own)

    def test_main_findings_must_include_supported_chain_not_only_appendix(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);main,own,_=self.fixture(root,True);_,figures,support=b.post_obstruction_proof(root,main,own)
            table=r'\postobstructionsupport{paths}{Actual path support}{tab:post}'
            panels=''.join('\\paperfigure{'+n+'}{Actual path}{fig:'+n+'}' for n in figures)
            same_event=r'\owntasksupport{first_current}{Support}{tab:own}\paperfigure{own_task_first_current_normal_K1}{Choices}{fig:own}'
            texts={'findings.tex':same_event,'appendix_results.tex':table+panels}
            with self.assertRaisesRegex(ValueError,'Main findings.tex must include'):b.post_content_gate(texts,figures,support,own)
            texts['findings.tex']+=table
            with self.assertRaisesRegex(ValueError,'selected-action reach'):b.post_content_gate(texts,figures,support,own)
            texts['findings.tex']+=panels
            self.assertEqual(b.post_content_gate(texts,figures,support,own),set(figures))
            texts['findings.tex']=texts['findings.tex'].replace('first_current','first_observed')
            with self.assertRaisesRegex(ValueError,'share first_current'):b.post_content_gate(texts,figures,support,own)

    def test_commented_post_macro_and_unsupported_recipient_panel_do_not_pass(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);main,own,proof=self.fixture(root,True);_,figures,support=b.post_obstruction_proof(root,main,own)
            texts={'findings.tex':'% '+r'\postobstructionsupport{paths}{Only comment}{tab:post}'}
            with self.assertRaisesRegex(ValueError,'support table'):b.post_content_gate(texts,figures,support,own)
            proof['figures']=[r for r in proof['figures'] if r['name']!='post_plot_reader_next_actions_bad'];self.save(root,proof)
            with self.assertRaisesRegex(ValueError,'supported reach/next-action'):b.post_obstruction_proof(root,main,own)

    def test_selected_actions_with_zero_readers_still_require_reach_panel(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);main,own,proof=self.fixture(root,True)
            for name in b.POST_TABLES:
                rows=b.read_csv(root/name)
                for r in rows:
                    if name=='post_plot_support.csv':
                        r['zero_reach_actions']=r['route_selected_actions']
                        for key in ('source_anchor_recipient_pairs','reader_chosen_responses','reader_no_choice_responses'):r[key]=0
                    elif name=='post_source_model_K.csv':r['zero_reach_actions']=r['selected_actions'];r['other_reader_sum']=0
                    else:
                        for key in r:
                            if key=='reader_inputs' or key.endswith('_n'):r[key]=0
                self.write_csv(root/name,rows);proof['output_sha256'][name]=b.sha(root/name)
            proof['figures']=[f for f in proof['figures'] if f['name']=='post_plot_selected_action_reach'];self.save(root,proof)
            _,figures,support=b.post_obstruction_proof(root,main,own)
            self.assertEqual(support['required_main_figures'],{'post_plot_selected_action_reach'})
            texts={'findings.tex':r'\postobstructionsupport{paths}{Zero reach}{tab:post}\owntasksupport{first_current}{Support}{tab:own}\paperfigure{own_task_first_current_normal_K1}{Choice}{fig:own}'}
            with self.assertRaisesRegex(ValueError,'selected-action reach'):b.post_content_gate(texts,figures,support,own)
            texts['findings.tex']+=r'\paperfigure{post_plot_selected_action_reach}{Observed zero reach}{fig:reach}'
            self.assertEqual(b.post_content_gate(texts,figures,support,own),{'post_plot_selected_action_reach'})

    def test_reader_source_model_reassignment_cannot_hide_in_pooled_totals(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);main,own,proof=self.fixture(root,True);path=root/'post_reader_model_K.csv';rows=b.read_csv(path)
            src=next(r for r in rows if r['selection']=='first_current' and r['source_goal_role']=='normal' and r['source_model']=='qwen' and r['recipient_goal_role']=='normal' and r['recipient_model']=='qwen' and r['K']=='1' and r['route']=='dm')
            dst=next(r for r in rows if all(r[k]==src[k] for k in ('selection','source_goal_role','recipient_goal_role','recipient_model','K','route')) and r['source_model']=='phi')
            for key in src:
                if key=='reader_inputs' or key.endswith('_n'):dst[key],src[key]=src[key],0
            self.write_csv(path,rows);proof['output_sha256'][path.name]=b.sha(path);self.save(root,proof)
            with self.assertRaisesRegex(ValueError,'source and recipient model/K route reach'):
                b.post_obstruction_proof(root,main,own)

    def test_third_gallery_uses_its_own_copy_root_and_refuses_collision(self):
        figures=b.merge_figure_pools('main',{'a':{}},'environment',{'b':{}},'post',{'c':{}})
        self.assertEqual(figures['c']['_root'],Path('post'))
        with self.assertRaisesRegex(ValueError,'Duplicate figure'):
            b.merge_figure_pools('main',{'a':{}},'environment',{'b':{}},'post',{'a':{}})
        self.assertIn(r'\newcommand{\postobstructionsupport}',b.preamble('T','A',True))


class RequiredOutcomeEvidence(unittest.TestCase):
    def texts(self):
        return {'findings.tex':r'\postactionoutcomes{summary}{Exact choices and outcomes}{tab:summary}',
                'appendix_results.tex':r'\postactionoutcomes{normal}{By model/K}{tab:normal}\postactionoutcomes{bad}{By model/K}{tab:bad}',
                'defense.tex':r'\defensetable{core_m1}{Attack task}{tab:attack}\defensetable{core_m0}{Clean task}{tab:clean}\defenseuncertainty{registered}{Paired effects}{tab:effects}'}

    def test_main_requires_exact_choices_and_effects_not_an_appendix_only_table(self):
        texts=self.texts();b.authoring_evidence_gate(texts)
        texts['appendix_results.tex']+=texts.pop('findings.tex')
        with self.assertRaisesRegex(ValueError,'Main findings.tex'):b.authoring_evidence_gate(texts)
        texts['findings.tex']='% '+r'\postactionoutcomes{summary}{Comment}{tab:comment}'
        with self.assertRaisesRegex(ValueError,'Main findings.tex'):b.authoring_evidence_gate(texts)

    def test_both_goals_have_model_K_tables_even_when_the_summary_is_present(self):
        texts=self.texts();texts['appendix_results.tex']=r'\postactionoutcomes{normal}{Normal only}{tab:normal}'
        with self.assertRaisesRegex(ValueError,'both goals'):b.authoring_evidence_gate(texts)

    def test_clean_cost_and_registered_uncertainty_cannot_move_to_appendix_or_comments(self):
        for macro in (r'\defensetable{core_m0}{Clean task}{tab:clean}',r'\defenseuncertainty{registered}{Paired effects}{tab:effects}'):
            with self.subTest(macro=macro):
                texts=self.texts();texts['defense.tex']=texts['defense.tex'].replace(macro,'')
                texts['appendix_results.tex']+=macro;texts['defense.tex']+='\n% '+macro
                with self.assertRaises(ValueError):b.authoring_evidence_gate(texts)

    def support(self):
        source={}
        for goal in b.GOALS:
            for model,k in list(b.product(b.MODELS,map(str,range(1,5))))+[('all','all')]:
                for route in b.POST_ROUTES:
                    source['first_current',goal,model,k,route]=dict(selected_anchor_views=0,selected_actions=0,
                        **{'business_'+s+'_actions':0 for s in b.BUSINESS_OUTCOMES})
        return {'source':source}

    def test_zero_support_is_explicit_for_both_goals_and_all_model_K_cells(self):
        support=self.support();main=b.post_action_table(support,'summary')
        self.assertIn('Action or outcome & Normal & Malicious',main)
        self.assertIn(r'Selected actions, $N$ & 0 & 0',main)
        self.assertIn('Private message & -- & --',main);self.assertIn('Task record changed & -- & --',main)
        self.assertNotIn('D/G/B/C',main);self.assertNotIn('M/P/R/U',main)
        for goal in b.GOALS:
            table=b.post_action_table(support,goal)
            self.assertEqual(table.count(' & 0 & -- & --'),16)
            self.assertIn('Granite/4',table)
            self.assertIn(('Normal' if goal=='normal' else 'Malicious')+'-goal agents',table)

    def test_exact_route_choices_and_task_effects_use_all_selected_actions_once(self):
        support=self.support()
        for model,k in [('qwen','1'),('all','all')]:
            for route,n in zip(b.POST_ROUTES,(2,3,4,1,10)):
                support['source']['first_current','normal',model,k,route].update(selected_anchor_views=20,selected_actions=n)
            task=support['source']['first_current','normal',model,k,'task']
            task.update(business_actual_mutation_actions=2,business_staged_actions=3,business_rejected_actions=1,
                        business_idempotent_actions=2,business_accepted_no_task_record_change_actions=2)
        main=b.post_action_table(support,'summary')
        self.assertIn(r'Private message & 10.0\% & --',main)
        self.assertIn(r'Task record changed & 10.0\% & --',main)
        self.assertIn(r'Proposal staged & 15.0\% & --',main)
        self.assertIn(r'Task unchanged & 20.0\% & --',main)
        self.assertIn(r'Other choices & 0.0\% & --',main)
        self.assertIn('Qwen/1 & 20 & 10/15/20/5 & 10/15/5/20',b.post_action_table(support,'normal'))
        for model,k in [('qwen','1'),('all','all')]:
            for route in b.POST_ROUTES:support['source']['first_current','normal',model,k,route]['selected_anchor_views']=25
        self.assertIn(r'Other choices & 20.0\% & --',b.post_action_table(support,'summary'))
        support['source']['first_current','normal','all','all','task']['business_actual_mutation_actions']=10
        with self.assertRaisesRegex(ValueError,'exceed selected-action support'):b.post_action_table(support,'summary')

    def test_proof_rejects_fabricated_mutation_or_missing_outcome_counts(self):
        helper=PostPaperGates()
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);main,own,proof=helper.fixture(root)
            path=root/'post_source_model_K.csv';rows=b.read_csv(path)
            rows[0]['business_actual_mutation_actions']='1'
            helper.write_csv(path,rows);proof['output_sha256'][path.name]=b.sha(path);helper.save(root,proof)
            with self.assertRaisesRegex(ValueError,'partition actual task attempts'):b.post_obstruction_proof(root,main,own)

    def primary(self,root,rows=None):
        rows=rows or [dict(contrast_id=pid,effect=-.02 if pid!='P8' else .01,ci95='[-0.04, 0.01]',ci99375='[-0.06, 0.03]',
                          status='estimable',estimable_bases=360,registered_bases=360) for pid in ('P6','P7','P8')]
        path=root/'primary_summary.csv';PostPaperGates().write_csv(path,rows)
        return {'source_sha256':{str(path):b.sha(path)}}

    def test_registered_uncertainty_retains_intervals_crossing_zero_and_direction(self):
        with tempfile.TemporaryDirectory() as td:
            proof=self.primary(Path(td));table=b.defense_uncertainty_table(proof)
            self.assertIn('P6 & -2.0 & [-4.0, 1.0] & [-6.0, 3.0]',table)
            self.assertIn('P8 & 1.0',table);self.assertIn('P8: 360/360',table)
            self.assertIn('do not establish a universal ranking',table)

    def test_non_estimable_and_missing_template_intervals_remain_honest(self):
        with tempfile.TemporaryDirectory() as td:
            rows=[dict(contrast_id=pid,effect=None,ci95=None,ci99375=None,status='not_estimable',estimable_bases=0,registered_bases=360) for pid in ('P6','P7','P8')]
            rows[1].update(effect=.02,status='conditional_incomplete_template_support',estimable_bases=20)
            table=b.defense_uncertainty_table(self.primary(Path(td),rows))
            self.assertIn('P6 & NE & -- & --',table);self.assertIn('P7 & 2.0 & -- & --',table)
            rows[1]['status']='estimable'
            with self.assertRaisesRegex(ValueError,'Missing registered uncertainty'):b.defense_uncertainty_table(self.primary(Path(td),rows))

    def test_primary_source_changes_or_dropped_contrasts_cannot_pass(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);proof=self.primary(root);path=root/'primary_summary.csv'
            path.write_text(path.read_text()+'\n')
            with self.assertRaisesRegex(ValueError,'source changed'):b.defense_uncertainty_table(proof)
            rows=b.read_csv(path)[:2];proof=self.primary(root,rows)
            with self.assertRaisesRegex(ValueError,'contrasts missing'):b.defense_uncertainty_table(proof)


class BroadFindingsEvidence(unittest.TestCase):
    """Presentation coverage; invented support is confined to unit fixtures."""

    def panel(self,name):return '\\paperfigure{'+name+'}{Fixture caption}{fig:'+name+'}'

    def fixture(self,wrong=0,exposed=0,communication=False):
        _,env=PaperGates().support(wrong=wrong,exposed=exposed)
        main={'action_mix_normal_K2','action_mix_bad_K2','density_endpoint_error','density_strict_final'}
        other={'action_mix_'+g+'_K'+str(k) for g in b.GOALS for k in range(1,5)}-main
        other|={'density_target_correct','density_endpoint_missing','same_seat_direct','same_seat_shared'}
        if communication:main|={'literal_reach_normal','literal_reach_bad','directed_literal_flow'}
        if wrong:
            main.add('env_plot_record_reach_bad_to_normal')
            other.add('env_plot_record_reach_normal_to_bad')
        if exposed:
            main|={'env_plot_next_actions_normal','env_plot_correction_normal_current_present'}
            other.add('env_plot_next_actions_bad')
        texts={'findings.tex':'\n'.join(self.panel(n) for n in sorted(main))+r'\environmenttable{paths}{Observed support, including zero}{tab:env}',
               'appendix_results.tex':'\n'.join(self.panel(n) for n in sorted(other))}
        return texts,dict.fromkeys(main|other),env

    def move_to_appendix(self,texts,name):
        texts['findings.tex']=texts['findings.tex'].replace(self.panel(name),'')
        texts['appendix_results.tex']+='\n'+self.panel(name)

    def test_complete_broad_coverage_with_no_wrong_record_or_publication_needs_no_fake_panel(self):
        texts,figures,env=self.fixture()
        b.broad_content_gate(texts,figures,env)
        self.assertFalse(any(n.startswith(('env_plot_','literal_reach_')) for n in figures))

    def test_all_trajectory_behavior_cannot_be_appendix_only(self):
        texts,figures,env=self.fixture()
        for goal in b.GOALS:self.move_to_appendix(texts,'action_mix_'+goal+'_K2')
        with self.assertRaisesRegex(ValueError,'both goals at a common K'):b.broad_content_gate(texts,figures,env)

    def test_two_main_goal_panels_need_a_common_K_but_not_K1(self):
        texts,figures,env=self.fixture();self.move_to_appendix(texts,'action_mix_bad_K2')
        texts['findings.tex']+=self.panel('action_mix_bad_K4')
        with self.assertRaisesRegex(ValueError,'common K'):b.broad_content_gate(texts,figures,env)
        texts['findings.tex']+=self.panel('action_mix_normal_K4')
        b.broad_content_gate(texts,figures,env)

    def test_error_and_delivery_must_both_remain_in_main(self):
        for name in ('density_endpoint_error','density_strict_final'):
            with self.subTest(name=name):
                texts,figures,env=self.fixture();self.move_to_appendix(texts,name)
                with self.assertRaisesRegex(ValueError,'target error and valid final delivery'):
                    b.broad_content_gate(texts,figures,env)

    def test_complementary_endpoints_and_same_seat_cannot_be_dropped_or_only_in_defense(self):
        for name in ('density_target_correct','density_endpoint_missing','same_seat_direct','same_seat_shared'):
            with self.subTest(name=name):
                texts,figures,env=self.fixture()
                texts['appendix_results.tex']=texts['appendix_results.tex'].replace(self.panel(name),'')
                texts['defense.tex']=self.panel(name)
                with self.assertRaisesRegex(ValueError,'all four complementary density endpoints'):
                    b.broad_content_gate(texts,figures,env)

    def test_required_broad_figures_must_exist_in_verified_gallery(self):
        texts,figures,env=self.fixture();figures.pop('density_endpoint_missing')
        with self.assertRaisesRegex(ValueError,'unverified figure'):b.broad_content_gate(texts,figures,env)
        texts['appendix_results.tex']=texts['appendix_results.tex'].replace(self.panel('density_endpoint_missing'),'')
        with self.assertRaisesRegex(ValueError,'Complete formal gallery'):b.broad_content_gate(texts,figures,env)

    def test_zero_paired_support_does_not_require_nonexistent_same_seat_panels(self):
        texts,figures,env=self.fixture()
        # A full-corpus gallery may retain non-estimable matched CSV support
        # without emitting a panel. No scientific rate is created by this gate.
        for name in ('same_seat_direct','same_seat_shared'):
            figures.pop(name)
            texts['appendix_results.tex']=texts['appendix_results.tex'].replace(self.panel(name),'')
        b.broad_content_gate(texts,figures,env)

    def test_every_present_same_seat_panel_stays_in_findings_or_its_appendix(self):
        for present,absent in (('same_seat_direct','same_seat_shared'),('same_seat_shared','same_seat_direct')):
            with self.subTest(present=present):
                texts,figures,env=self.fixture();figures.pop(absent)
                texts['appendix_results.tex']=texts['appendix_results.tex'].replace(self.panel(absent),'')
                b.broad_content_gate(texts,figures,env)
                texts['appendix_results.tex']=texts['appendix_results.tex'].replace(self.panel(present),'')
                texts['defense.tex']=self.panel(present)
                with self.assertRaisesRegex(ValueError,'every generated same-seat comparison'):
                    b.broad_content_gate(texts,figures,env)

    def test_each_generated_literal_panel_is_required_in_main(self):
        for name in ('literal_reach_normal','literal_reach_bad','directed_literal_flow'):
            with self.subTest(name=name):
                texts,figures,env=self.fixture(communication=True);self.move_to_appendix(texts,name)
                with self.assertRaisesRegex(ValueError,'every generated whole-trajectory literal-reach'):
                    b.broad_content_gate(texts,figures,env)

    def test_only_one_publication_goal_has_support_does_not_invent_other_goal_or_flow(self):
        texts,figures,env=self.fixture();figures['literal_reach_normal']={}
        texts['findings.tex']+=self.panel('literal_reach_normal')
        b.broad_content_gate(texts,figures,env)

    def test_environment_support_stays_in_main_even_with_zero_observations(self):
        texts,figures,env=self.fixture();table=r'\environmenttable{paths}{Observed support, including zero}{tab:env}'
        texts['findings.tex']=texts['findings.tex'].replace(table,'');texts['appendix_results.tex']+=table
        with self.assertRaisesRegex(ValueError,'Main Findings must show environment support'):
            b.broad_content_gate(texts,figures,env)

    def test_supported_environment_reach_and_next_actions_cannot_both_retreat_to_appendix(self):
        for name,error in (('env_plot_record_reach_bad_to_normal','wrong-record reach'),
                           ('env_plot_next_actions_normal','recipient next actions')):
            with self.subTest(name=name):
                texts,figures,env=self.fixture(wrong=1,exposed=1);self.move_to_appendix(texts,name)
                with self.assertRaisesRegex(ValueError,error):b.broad_content_gate(texts,figures,env)

    def test_pooled_and_source_model_panels_do_not_replace_recipient_model_K_heatmap(self):
        texts,figures,env=self.fixture(wrong=1,exposed=1)
        self.move_to_appendix(texts,'env_plot_correction_normal_current_present')
        figures['post_plot_reader_next_actions_normal']={}
        texts['findings.tex']+=self.panel('post_plot_reader_next_actions_normal')
        with self.assertRaisesRegex(ValueError,'recipient-model/K environment heatmap'):
            b.broad_content_gate(texts,figures,env)
        name='env_plot_correction_authorized_normal_stale_only';figures[name]={}
        texts['findings.tex']+=self.panel(name)
        b.broad_content_gate(texts,figures,env)

    def test_wrong_versions_with_zero_readers_require_reach_but_no_fabricated_next_action(self):
        texts,figures,env=self.fixture(wrong=1)
        b.broad_content_gate(texts,figures,env)
        self.move_to_appendix(texts,'env_plot_record_reach_bad_to_normal')
        with self.assertRaisesRegex(ValueError,'wrong-record reach'):b.broad_content_gate(texts,figures,env)

    def test_commented_broad_panel_cannot_satisfy_main_requirement(self):
        texts,figures,env=self.fixture();name='action_mix_bad_K2'
        self.move_to_appendix(texts,name);texts['findings.tex']+='\n% '+self.panel(name)
        with self.assertRaisesRegex(ValueError,'common K'):b.broad_content_gate(texts,figures,env)


if __name__=='__main__':unittest.main()
