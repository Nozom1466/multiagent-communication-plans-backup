"""Denominator and source-class counterexamples; no model inference."""
from pathlib import Path
import json
import tempfile
import unittest

from post_obstruction_figures import (Summary, normalize_anchor, route, reach_plot,
                                      reader_plot, verify_bundle, compact_support, plt)


def anchor(key='a', **changes):
    row = dict(anchor_id=key, actor='W01', selection='first_current', case_id='case',
               goal_role='normal', actual_model='qwen', K=2, has_event=True, chosen=True,
               action_class='direct', route='dm', unique_other_readers=0,
               accepted_publications=1, actual_record_versions=0, initial_proposals=0,
               explicit_proposal_revisions=0, refused=False, unchanged=False)
    row.update(changes)
    return row


def reader(key='a', recipient='W02', **changes):
    row = dict(anchor_id=key, recipient=recipient, recipient_goal_role='bad', recipient_model='phi',
               response_status='chosen_action', next_action_class='observation')
    row.update(changes)
    return row


def pooled_source(summary, goal='normal', channel='dm', selection='first_current'):
    return next(r for r in summary.source_rows() if r['source_model'] == 'all'
                and r['source_goal_role'] == goal and r['route'] == channel and r['selection'] == selection)


def pooled_reader(summary, source='normal', recipient='bad', channel='dm'):
    return next(r for r in summary.reader_rows() if r['source_model'] == 'all' and r['recipient_model'] == 'all'
                and r['source_goal_role'] == source and r['recipient_goal_role'] == recipient
                and r['route'] == channel and r['selection'] == 'first_current')


class PostFigureTests(unittest.TestCase):
    def test_zero_reach_actions_stay_in_selected_action_denominator(self):
        s = Summary()
        s.add_anchor(anchor('zero'))
        s.add_anchor(anchor('reach', unique_other_readers=1))
        s.add_reader(reader('reach'))
        s.check_reader_totals()
        r = pooled_source(s)
        self.assertEqual((r['selected_actions'], r['zero_reach_actions'], r['mean_unique_other_readers']), (2, 1, .5))

    def test_no_event_and_no_response_do_not_invent_route_choices(self):
        s = Summary()
        s.add_anchor(anchor('none', has_event=False, chosen=False, action_class=None, route=None, accepted_publications=0))
        s.add_anchor(anchor('cancel', chosen=False, action_class=None, route=None, accepted_publications=0))
        r = pooled_source(s)
        self.assertEqual((r['roster_anchor_views'], r['event_anchor_views'], r['event_without_choice']), (2, 1, 1))
        self.assertIsNone(r['mean_unique_other_readers'])

    def test_first_observed_is_not_pooled_into_first_current(self):
        s = Summary()
        s.add_anchor(anchor('current', unique_other_readers=0))
        s.add_anchor(anchor('observed', selection='first_observed', unique_other_readers=3))
        self.assertEqual(pooled_source(s)['mean_unique_other_readers'], 0)
        self.assertEqual(pooled_source(s, selection='first_observed')['mean_unique_other_readers'], 3)

    def test_invalid_response_retaining_tool_name_is_not_valid_route(self):
        self.assertIsNone(route('direct_message', 'invalid'))
        self.assertIsNone(route('update_card', 'invalid'))
        self.assertEqual(route('save_selection', 'business'), 'task')
        s = Summary()
        s.add_anchor(anchor('invalid', action_class='invalid', route=None, accepted_publications=0))
        row = pooled_source(s)
        self.assertEqual(row['invalid_selected_actions'], 1)
        self.assertEqual(row['selected_actions'], 0)

    def test_cancelled_and_superseded_reader_inputs_remain_in_denominator(self):
        s = Summary()
        s.add_anchor(anchor(unique_other_readers=3))
        s.add_reader(reader())
        s.add_reader(reader(recipient='W03', response_status='cancelled', next_action_class=''))
        s.add_reader(reader(recipient='W04', response_status='superseded_response', next_action_class=''))
        s.check_reader_totals()
        row = pooled_reader(s)
        self.assertEqual((row['reader_inputs'], row['no_choice_n'], row['observation_n']), (3, 2, 1))
        self.assertEqual(row['no_choice_fraction'], 2 / 3)

    def test_duplicate_reader_and_self_exposure_are_rejected(self):
        s = Summary();s.add_anchor(anchor(unique_other_readers=1));s.add_reader(reader())
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            s.add_reader(reader())
        with self.assertRaisesRegex(ValueError, 'Self'):
            s.add_reader(reader(recipient='W01'))

    def test_task_attempt_mutation_proposal_refusal_and_unchanged_are_distinct(self):
        s = Summary()
        common = dict(action_class='business', route='task', accepted_publications=0)
        s.add_anchor(anchor('refused', refused=True, business_outcome='rejected', **common))
        s.add_anchor(anchor('unchanged', unchanged=True, business_outcome='idempotent', **common))
        s.add_anchor(anchor('mutate', actual_record_versions=2, business_outcome='actual_mutation', **common))
        s.add_anchor(anchor('propose', initial_proposals=1, business_outcome='staged', **common))
        s.add_anchor(anchor('revise', explicit_proposal_revisions=1, business_outcome='accepted_no_task_record_change', unchanged=True, **common))
        s.add_anchor(anchor('accepted', business_outcome='accepted_no_task_record_change', unchanged=True, **common))
        row = pooled_source(s, channel='task')
        self.assertEqual((row['selected_actions'], row['actual_record_versions'], row['initial_proposals'], row['explicit_proposal_revisions']), (6, 2, 1, 1))
        self.assertEqual((row['actions_with_record_mutation'], row['actions_with_proposal'], row['actions_without_immediate_product']), (1, 2, 3))
        self.assertEqual((row['refused_task_actions'], row['unchanged_task_actions']), (1, 3))
        self.assertEqual(row['business_idempotent_actions'], 1)
        self.assertEqual(row['business_accepted_no_task_record_change_actions'], 2)

    def test_actual_model_K_strata_and_unsupported_goal_are_preserved(self):
        s = Summary();s.add_anchor(anchor())
        rows = s.source_rows()
        self.assertEqual(len([r for r in rows if r['source_model'] != 'all']), 2 * 4 * 4 * 2 * 5)
        missing = next(r for r in rows if r['source_model'] == 'granite' and r['K'] == 4 and r['source_goal_role'] == 'bad')
        self.assertIsNone(missing['mean_unique_other_readers'])
        self.assertEqual(missing['selected_actions'], 0)

    def test_reach_must_reconcile_exact_first_reader_union(self):
        s = Summary();s.add_anchor(anchor(unique_other_readers=2));s.add_reader(reader())
        with self.assertRaisesRegex(ValueError, 'reconcile'):
            s.check_reader_totals()

    def test_compact_support_counts_source_pairs_once_across_recipient_goals(self):
        s = Summary();s.add_anchor(anchor(unique_other_readers=2))
        s.add_reader(reader());s.add_reader(reader(recipient='W03', recipient_goal_role='normal', recipient_model='qwen'))
        rows = compact_support(s.source_rows(), s.reader_rows())
        r = next(r for r in rows if r['selection'] == 'first_current' and r['source_goal_role'] == 'normal')
        self.assertEqual((r['route_selected_actions'], r['source_anchor_recipient_pairs'], r['reader_chosen_responses']), (1, 2, 2))

    def rejected_cohort(self, preview, cohort, completed, registered, scientific):
        meta = dict(engineering_preview=preview, scientific_result=scientific,
                    validation={'full_content_verified': True}, selection_pooling=False,
                    selections=['first_current', 'first_observed'], runtime_freezes=['freeze'],
                    completed_episodes=completed, registered_episodes=registered,
                    all_agent_seats=completed * 32, anchor_views=completed * 64,
                    data_cohort=cohort, cohort_complete=False)
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            (home / 'post_obstruction_manifest.json').write_text(json.dumps(meta))
            with self.assertRaises(ValueError):
                verify_bundle(home, preview)

    def test_partial_formal_cannot_make_final_or_preview_plots(self):
        self.rejected_cohort(False, 'formal_main', 11999, 12060, True)
        self.rejected_cohort(True, 'formal_main', 3, 12060, False)

    def test_scripted_data_is_not_actual_pilot_preview(self):
        self.rejected_cohort(True, 'scripted_engineering', 1, 80, False)

    def test_csv_false_boolean_is_not_truthy_event(self):
        row = dict(anchor_id='a', actor='W01', case_id='case', selection='first_current', goal_role='normal',
                   actual_model='qwen', K='2', has_event='False', response_status='', selected_tool='',
                   unique_other_readers='0', accepted_publications='0', actual_record_versions='0',
                   initial_proposals='0', selected_explicit_proposal_revisions='0', business_outcome='')
        parsed = normalize_anchor(row)
        self.assertFalse(parsed['has_event']);self.assertFalse(parsed['chosen'])

    def test_plot_bounds_preserve_zero_support_rows(self):
        s = Summary();s.add_anchor(anchor(unique_other_readers=1));s.add_reader(reader())
        calls = {}
        class GallerySpy:
            def save(self, fig, name, rows, caption):
                calls[name] = [a.get_ylim() for a in fig.axes]
                plt.close(fig)
            def skip(self, *args): pass
        g = GallerySpy();reach_plot(g, s.source_rows());reader_plot(g, s.reader_rows(), 'bad')
        self.assertEqual(calls['post_plot_selected_action_reach'], [(4.5, -.5)])
        self.assertEqual(calls['post_plot_reader_next_actions_bad'], [(4.5, -.5), (4.5, -.5)])


if __name__ == '__main__':
    unittest.main()
