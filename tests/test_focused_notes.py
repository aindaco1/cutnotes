import unittest
from cutnotes_core.focused_notes import apply_focused_bodies,validate_focused_body,topical_source_excerpt
from cutnotes_core.grounded_notes import build_evidence,projected_time_markers


class FocusedNoteTests(unittest.TestCase):
    def test_replacement_preserves_unedited_text_and_source_heading(self):
        evidence=build_evidence('At 02:10 lower the impact. At 04:15 the rain is good.')
        draft='## Timestamp Notes\n### T001 — Sound\nLower all effects.\n### T002 — Rain\nThe rain is good.\n## General / Overall Notes\n* Good costumes.'
        revised=apply_focused_bodies(draft,{'T001':'Only lower the impact.'},evidence)
        self.assertEqual(revised,draft.replace('Lower all effects.','Only lower the impact.'))
        with self.assertRaises(ValueError):apply_focused_bodies(draft,{'T999':'Unknown.'},evidence)

    def test_incomplete_or_markup_output_is_rejected(self):
        for body in ['','## Heading','At 01:00 do this.','Use T001.','As S0001 says.','m<image|>mune','One\nTwo']:
            with self.subTest(body=body),self.assertRaises(ValueError):validate_focused_body(body)

    def test_time_projection_is_reversible_and_keeps_qualifications(self):
        source='At 120 one one thirty-one maybe music will change it. At 02:15 this works.'
        evidence=build_evidence(source)
        projected=projected_time_markers(source,evidence)
        self.assertIn('maybe music will change it.',projected)
        restored=projected
        for cue in evidence['times']:restored=restored.replace('{'+cue['id']+'}',cue['quote'])
        self.assertEqual(restored,source)
        self.assertTrue(evidence['times'][0]['uncertain'])

    def test_projection_rejects_stale_offsets_and_marker_collisions(self):
        source='At 02:15 this works.';evidence=build_evidence(source)
        with self.assertRaises(ValueError):projected_time_markers('Changed '+source,evidence)
        with self.assertRaises(ValueError):projected_time_markers('{T001} '+source,build_evidence('{T001} '+source))

    def test_literal_retrieval_includes_later_topic_and_projects_verified_times(self):
        source='At 01:12 the chime is loud. '+ 'The chair is red. '*12+'At 05:43 the chime works, so maybe only the earlier one. This is a new thought.'
        evidence=build_evidence(source)
        excerpt=topical_source_excerpt(source,evidence,'T001')
        self.assertIn('maybe only the earlier one',excerpt['text'])
        self.assertIn('{T001}',excerpt['text'])
        self.assertIn('{T002}',excerpt['text'])
        self.assertNotIn('05:43',excerpt['text'])
        self.assertFalse(excerpt['complete'])
        with self.assertRaises(ValueError):topical_source_excerpt('Changed '+source,evidence,'T001')
        with self.assertRaises(ValueError):topical_source_excerpt(source,evidence,'T999')
