import copy
from pathlib import Path
import tempfile
import unittest

from pptx import Presentation
from pptx.util import Inches

import build_pastel_obstruction as b


def rows():
    result = []
    for goal in ('normal', 'bad'):
        for m in b.MS:
            absent = goal == 'bad' and m == 0
            row = dict(view='stable_role', selection='first_current', goal_role=goal, m=str(m),
                       selected_actions='0' if absent else '12', bases_with_active_role='0' if absent else '3')
            for field, value in zip(b.FIELDS, (.1, .2, .3, .2, .2, .0)):
                row[field + '_equal_base_fraction'] = '' if absent else str(value)
            result.append(row)
    return result


class ObstructionChartTests(unittest.TestCase):
    def test_preserves_all_ten_cells_and_structural_absence(self):
        actual = b.validate_rows(rows())
        self.assertEqual(len(actual), 10)
        self.assertIsNone(b.percent(actual, 'bad', 0, 'direct'))

    def test_absent_never_becomes_zero_behavior(self):
        candidate = rows()
        candidate[5]['direct_equal_base_fraction'] = '0'
        with self.assertRaisesRegex(ValueError, 'NA'):
            b.validate_rows(candidate)

    def test_duplicate_or_missing_registered_cell_rejected(self):
        for candidate in (rows()[:-1], rows() + [rows()[0]]):
            with self.assertRaises(ValueError):
                b.validate_rows(candidate)

    def test_six_bins_need_same_complete_denominator(self):
        candidate = rows()
        candidate[0]['invalid_equal_base_fraction'] = '.2'
        with self.assertRaisesRegex(ValueError, 'sum to one'):
            b.validate_rows(candidate)

    def test_takeaway_uses_values_not_fixed_direction(self):
        candidate = rows()
        candidate[0]['record_changed_equal_base_fraction'] = '.6'
        candidate[0]['task_no_record_change_equal_base_fraction'] = '0'
        candidate[0]['direct_equal_base_fraction'] = '0'
        statement = b.takeaway(b.validate_rows(candidate))
        self.assertIn('60.0% at m=0, 30.0% at m=8', statement)
        self.assertNotIn('increase', statement)

    def test_new_pages_are_proposals_not_historical_results(self):
        prs = Presentation()
        prs.slide_width = Inches(13.333333)
        prs.slide_height = Inches(7.5)
        for unused in range(7):
            prs.slides.add_slide(prs.slide_layouts[6])
        b.proposed_safeguards(prs)
        self.assertEqual(len(prs.slides), 9)
        for slide in list(prs.slides)[7:]:
            visible = '\n'.join(s.text for s in slide.shapes if s.has_text_frame)
            self.assertIn('Possible safeguards:', visible)
            self.assertTrue('not yet implemented or evaluated' in visible or 'no measured benefit' in visible)
            self.assertNotIn('→', visible)
            self.assertNotIn('9/180', visible)
            self.assertIn('尚未实现', slide.notes_slide.notes_text_frame.text)


if __name__ == '__main__':
    unittest.main()
