import unittest
from cutnotes_core.meaning_review import review_packet


class MeaningReviewTests(unittest.TestCase):
    def test_risky_scope_and_caveat_have_exact_source_context(self):
        source='At 01:08 the hit feels loud, though the music is temporary. Maybe lower all effects. Actually, only that hit needs lowering. An insert could work elsewhere.'
        draft='### T001 — Sound\nLower all effects.\n## General / Overall Notes\n* An insert could help.'
        packet=review_packet(source,draft)
        self.assertEqual(packet['broad_draft_statements_to_check'][0]['paragraph_id'],'T001')
        kinds={k for c in packet['source_cards'] for k in c['kinds']}
        self.assertEqual(kinds,{'timed_qualification_check','possible_revision_or_reaffirmation','independent_scope_check'})
        for card in packet['source_cards']:
            self.assertEqual(card['quote'],source[card['start']:card['end']])

    def test_reaffirmations_are_not_mislabeled_as_errors_or_automatic_edits(self):
        source='At 01:08 use a smaller title. I still mean all titles should be smaller.'
        draft='### T001 — Title\nMake this title smaller.\n## General / Overall Notes\n* All titles should be smaller.'
        packet=review_packet(source,draft)
        self.assertIsNone(packet['detected_error_count'])
        self.assertFalse(packet['semantic_correctness_proven'])
        self.assertEqual(packet['status'],'human_review_required')

    def test_empty_checklist_cannot_approve_a_draft(self):
        packet=review_packet('The image is beautiful.','## General / Overall Notes\n* The image is beautiful.')
        self.assertEqual(packet['source_cards'],[])
        self.assertEqual(packet['status'],'human_review_required')
