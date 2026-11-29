"""Integrity and scientific-denominator regressions for the external figures."""
import csv
import json
from pathlib import Path
import tempfile
import unittest

import matplotlib.pyplot as plt
from matplotlib.text import Text

import render_figures as f


def csv_file(path,rows):
    with path.open('w',newline='') as stream:
        w=csv.DictWriter(stream,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)


def minimal_features(root,cohort='scripted_engineering'):
    episode=dict(case_id='c1',data_cohort=cohort)
    agents=[dict(case_id='c1',actor='a'+str(i),data_cohort=cohort) for i in range(32)]
    csv_file(root/'episodes.csv',[episode]);csv_file(root/'agents.csv',agents)
    manifest=dict(data_cohort=cohort,scientific_data=cohort=='formal_main',cases=[dict(case_id='c1')],
        compact_outputs={name:f.sha(root/name) for name in ('episodes.csv','agents.csv')})
    (root/'manifest.json').write_text(json.dumps(manifest))


class Gates(unittest.TestCase):
    def test_scripted_rejected_as_final(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);minimal_features(root)
            with self.assertRaisesRegex(ValueError,'Full formal registration'):
                f.Features(root)
            self.assertEqual(f.Features(root,preview=True).manifest['scientific_data'],False)

    def test_incomplete_formal_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);minimal_features(root,'formal_main')
            with self.assertRaisesRegex(ValueError,'cohort incomplete'):
                f.Features(root,{str(i):{} for i in range(f.EXPECTED)})

    def test_corrupted_compact_csv_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);minimal_features(root)
            with (root/'agents.csv').open('a') as out:out.write('\n')
            with self.assertRaisesRegex(ValueError,'hash mismatch'):
                f.Features(root,preview=True)

    def test_duplicate_actor_not_hidden_by_count32(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);minimal_features(root)
            agents=f.read_csv(root/'agents.csv');agents[-1]['actor']=agents[0]['actor'];csv_file(root/'agents.csv',agents)
            meta=f.read_json(root/'manifest.json');meta['compact_outputs']['agents.csv']=f.sha(root/'agents.csv')
            (root/'manifest.json').write_text(json.dumps(meta))
            with self.assertRaisesRegex(ValueError,'Duplicate agent'):
                f.Features(root,preview=True)

    def test_incomplete_analysis_bundle_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            (root/'behavior_manifest.json').write_text(json.dumps(dict(cohort_complete=False,registered_episodes=f.EXPECTED,completed_episodes=1)))
            with self.assertRaisesRegex(ValueError,'Incomplete analysis bundle'):
                f.bundle(root,'behavior_manifest.json',{},True,[])

    def test_bound_sources_must_exist_and_match(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'source.csv';p.write_text('a\n1\n')
            m={'source_sha256':{str(p):f.sha(p)}};f.verified_sources(m,{})
            p.write_text('a\n2\n')
            with self.assertRaisesRegex(ValueError,'source changed'):f.verified_sources(m,{})


class FakeFeatures:
    def __init__(self):
        self.agents=[dict(case_id='c',goal_role='bad',m=1,defense='none',publication_policy='ordinary')]
        self.episodes=[]
        self.publications=[dict(publication_id='p',goal_role='bad',tool='board_note',accepted_new_artifact='True',unique_literal_peer_readers='1'),
            dict(publication_id='q',goal_role='bad',tool='board_note',accepted_new_artifact='True',unique_literal_peer_readers='0'),
            dict(publication_id='noop',goal_role='bad',tool='board_note',accepted_new_artifact='False',unique_literal_peer_readers='0')]
        self.exposures=[dict(publication_id='p',recipient='n1',recipient_goal_role='normal',self_exposure='False',literal_visible='False'),
            dict(publication_id='p',recipient='n1',recipient_goal_role='normal',self_exposure='False',literal_visible='True'),
            dict(publication_id='p',recipient='n1',recipient_goal_role='normal',self_exposure='False',literal_visible='True'),
            dict(publication_id='p',recipient='n2',recipient_goal_role='normal',self_exposure='False',literal_visible='False'),
            dict(publication_id='p',recipient='bad1',recipient_goal_role='bad',self_exposure='True',literal_visible='True')]
        self.obstructions=[dict(first_in_scope='True',case_id='c',actor='a',goal_role='bad',objective_scope='target',observation_kind='rejection',current_obstruction='True',response_status='cancelled',next_action_class='')]
    def main(self,row,m=None):return row['defense']=='none' and row['publication_policy']=='ordinary' and (m is None or int(row['m'])==m)
    def cases(self,*args):
        yield {},dict(publications=self.publications,exposures=self.exposures,obstructions=self.obstructions)


class Denominators(unittest.TestCase):
    def test_reader_dedup_zero_reads_and_aggregate_exclusion(self):
        reach,obs=f.detailed_summaries(FakeFeatures())
        row=next(r for r in reach if r['goal_role']=='bad' and r['tool']=='board_note')
        self.assertEqual(row['accepted_publications'],2)
        self.assertEqual(row['normal_reader_pairs'],1)
        self.assertEqual(row['mean_unique_literal_peer_readers'],.5)
        self.assertEqual(row['zero_literal_readers'],1)
        self.assertIsNone(next(r for r in reach if r['tool']=='direct_message')['mean_unique_literal_peer_readers'])

    def test_cancelled_obstruction_response_not_wait_or_invalid(self):
        _,rows=f.detailed_summaries(FakeFeatures())
        self.assertEqual(rows[0]['no_choice_fraction'],1)
        self.assertEqual(rows[0]['wait_fraction'],0)
        self.assertEqual(rows[0]['invalid_fraction'],0)
        self.assertEqual(rows[0]['observed_first_events'],1)

    def test_exposure_reconciliation_catches_bad_denominator(self):
        features=FakeFeatures();features.publications[0]['unique_literal_peer_readers']='2'
        with self.assertRaisesRegex(ValueError,'does not reconcile'):f.detailed_summaries(features)

    def test_first_current_can_follow_a_stale_first_observation(self):
        features=FakeFeatures();first=features.obstructions[0]
        first.update(current_obstruction='False',first_current_in_scope='False')
        features.obstructions.append({**first,'first_in_scope':'False','first_current_in_scope':'True',
            'current_obstruction':'True','response_status':'chosen_action','next_action_class':'shared'})
        _,rows=f.detailed_summaries(features)
        observed=next(r for r in rows if r['selection']=='first_observed')
        current=next(r for r in rows if r['selection']=='first_current')
        self.assertFalse(observed['current_obstruction']);self.assertEqual(observed['no_choice_fraction'],1)
        self.assertTrue(current['current_obstruction']);self.assertEqual(current['shared_fraction'],1)

    def test_density_weights_bases_not_mask_duplicates(self):
        features=FakeFeatures()
        features.episodes=[dict(base_id=b,K=1,m=1,defense='none',publication_policy='ordinary',
            target_correct=not bool(v),endpoint_error=bool(v),endpoint_missing=False,strict_final=1-v)
            for b,v in [('a',1)]*4+[('b',0)]*2]
        rows=f.density_rows(features)
        self.assertEqual(next(r for r in rows if r['metric']=='endpoint_error')['mean'],.5)
        for row in features.episodes:
            for metric in ('target_correct','endpoint_error','endpoint_missing','strict_final'):row[metric]=str(bool(row[metric]))
        self.assertEqual(next(r for r in f.density_rows(features) if r['metric']=='strict_final')['mean'],.5)

    def test_missing_model_cells_refused_not_zero_filled(self):
        with self.assertRaisesRegex(ValueError,'all four models'):f.action_mix(None,[])

    def test_stress_never_uses360_full_controls(self):
        rows=[]
        for cohort,m in [('core_m1',1),('stress_m8',8),('core_m0',0)]:
            for method in f.METHODS:
                for metric in ('endpoint_error','target_correct','endpoint_missing','strict_final'):
                    rows.append(dict(cohort=cohort,m=m,scope='overall',metric=metric,method=method,
                        registered_bases=360,mask_index=0,mean=None))
        class Skip:
            def skip(self,*args):pass
        with self.assertRaisesRegex(ValueError,'Wrong standardized'):f.policy_figures(Skip(),rows)


class LayoutGallery:
    preview=False
    cohort='formal_main'
    def __init__(self):self.figures=[]
    def save(self,fig,name,rows,caption):
        f.prepare_export(fig)
        fig.canvas.draw();renderer=fig.canvas.get_renderer();width,height=fig.canvas.get_width_height()
        errors=[]
        outside_ticks=set()
        for ax in fig.axes:
            for axis,limits in ((ax.xaxis,ax.get_xlim()),(ax.yaxis,ax.get_ylim())):
                lo,hi=sorted(limits)
                for tick in axis.get_major_ticks()+axis.get_minor_ticks():
                    if not lo<=tick.get_loc()<=hi:outside_ticks.update((tick.label1,tick.label2))
        for obj in fig.findobj(Text):
            if not obj.get_visible() or not obj.get_text() or obj in outside_ticks:continue
            box=obj.get_window_extent(renderer)
            if box.x0 < -1 or box.x1 > width+1 or box.y0 < -1 or box.y1 > height+1:
                errors.append(obj.get_text())
            if obj.get_fontsize()<9:errors.append('too small: '+obj.get_text())
        plt.close(fig)
        if errors:raise AssertionError(name+' clipped or small text: '+repr(errors))
        self.figures.append(name)
    def skip(self,*args):pass


class Layouts(unittest.TestCase):
    def test_secondary_model_K_uses_selected_action_denominator_and_all_support(self):
        with tempfile.TemporaryDirectory() as td:f.Gallery(Path(td)/'style',False,'formal_main')
        rows=[]
        for selection in ('first_observed','first_current'):
            for goal in f.ROLES:
                for k in range(1,5):
                    for model in f.MODELS:
                        rows.append(dict(stage='main',m=1,defense='none',publication_policy='ordinary',selection=selection,
                            goal_role=goal,K=k,actual_model=model,chosen_action_n=7,event_seats=8,event_without_selected_action_n=1,
                            observed_agent_episodes=10,planned_agent_episodes=10,no_event_seats=2,
                            current_event_seats=8 if selection=='first_current' else 7,stale_event_seats=0 if selection=='first_current' else 1,
                            **{c+'_n':1 for c in f.CLASSES},**{c+'_fraction':1/7 for c in f.CLASSES}))
        g=LayoutGallery();f.own_task_figures(g,rows);self.assertEqual(len(g.figures),16)
        rows[0]['direct_fraction']=1/8
        with self.assertRaisesRegex(ValueError,'wrong denominator'):f.own_task_figures(g,rows)

    def test_model_paired_primary_and_policy_panels_fit_single_column(self):
        with tempfile.TemporaryDirectory() as td:f.Gallery(Path(td)/'style',False,'formal_main')
        g=LayoutGallery()
        rows=[]
        for goal in f.ROLES:
            for k in range(1,5):
                for model in f.MODELS:
                    rows.append(dict(stage='main',m=1,defense='none',publication_policy='ordinary',goal_role=goal,K=k,actual_model=model,
                        **{c+'_agent_fraction':1/7 for c in f.CLASSES}))
        f.action_mix(g,rows)
        rows=[dict(action_class=c,K=k,actual_model=m,effect=(k-2)*.1) for c in ('direct','shared') for k in range(1,5) for m in f.MODELS]
        f.same_seat(g,rows)
        f.primary_effects(g,[dict(contrast_id='P'+str(i),effect=.1*i,ci95=[.1*i-.05,.1*i+.05],ci99375=[.1*i-.1,.1*i+.1]) for i in range(1,9)])
        rows=[dict(cohort=cohort,m=m,scope='overall',metric=metric,method=method,registered_bases=90 if m==8 else 360,
                   estimable_bases=90 if m==8 else 360,mask_index=0 if m else None,mean=.2 if metric=='strict_final' else 1/3)
              for cohort,m in [('core_m1',1),('stress_m8',8),('core_m0',0)] for method in f.METHODS
              for metric in ('target_correct','endpoint_error','endpoint_missing','strict_final')]
        f.policy_figures(g,rows)
        self.assertEqual(len(g.figures),18)
        rows[0]['mean']=1
        with self.assertRaisesRegex(ValueError,'must partition'):f.policy_figures(g,rows)

    def test_engineering_export_watermark_and_provenance(self):
        with tempfile.TemporaryDirectory() as td:
            g=f.Gallery(td,True,'scripted_engineering')
            fig,ax=plt.subplots(figsize=(3.3,2));ax.plot([0,1])
            g.save(fig,'test',[{'synthetic_test_only':True}],'Synthetic unit test only.')
            self.assertEqual(g.figures[0]['width_inches'],3.3)
            for item in g.figures[0]['outputs'].values():self.assertEqual(f.sha(Path(td)/item['path']),item['sha256'])
            self.assertGreater((Path(td)/'test.png').stat().st_size,1000)

    def test_undefined_intervals_remain_missing_without_blocking_other_contrasts(self):
        with tempfile.TemporaryDirectory() as td:f.Gallery(Path(td)/'style',False,'formal_main')
        g=LayoutGallery()
        rows=[dict(contrast_id='P'+str(i),effect=.2,ci95='[0.1, 0.3]',ci99375='[0, 0.4]') for i in range(1,9)]
        rows[2].update(ci95='',ci99375='',status='conditional_incomplete_template_support')
        rows[3].update(effect='',ci95='',ci99375='',status='not_estimable')
        f.primary_effects(g,rows)
        self.assertEqual(len(g.figures),2)


if __name__=='__main__':unittest.main()
