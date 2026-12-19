"""Deterministic safety/grounding contracts for experimental source amendments."""
import copy
import unittest

from cutnotes_core.grounded_audit import apply_audit, draft_paragraphs


class GroundedAuditTests(unittest.TestCase):
    def setUp(self):
        self.source='At 02:10 the impact is too loud. Actually, only that impact needs lowering. Overall the costumes are great.'
        self.draft='## Timestamp Notes\n\n### T001 — Sound\n\nLower all the effects.\n\n## General / Overall Notes\n\n* The costumes are great.\n'
        self.audit={'edits':[{'id':'T001','text':'Only this impact needs lowering.',
                              'source_quotes':['Actually, only that impact needs lowering.']}], 'additions':[]}

    def test_exact_source_amendment_preserves_headings_and_unedited_material(self):
        result=apply_audit(self.draft,self.source,self.audit)
        self.assertEqual(result,self.draft.replace('Lower all the effects.','Only this impact needs lowering.'))
        self.assertEqual(self.source,'At 02:10 the impact is too loud. Actually, only that impact needs lowering. Overall the costumes are great.')

    def test_unsupported_quote_and_unknown_or_duplicate_id_fail(self):
        changes=[('source_quotes',['The source did not say this.']),('id','T999')]
        for key,value in changes:
            audit=copy.deepcopy(self.audit);audit['edits'][0][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):apply_audit(self.draft,self.source,audit)
        audit=copy.deepcopy(self.audit);audit['edits'].append(copy.deepcopy(audit['edits'][0]))
        with self.assertRaises(ValueError):apply_audit(self.draft,self.source,audit)

    def test_amendment_cannot_add_times_headings_or_model_control_tokens(self):
        for body in ['Use 04:00 instead.','## Another heading','m<image|>mune','Two\nparagraphs']:
            audit=copy.deepcopy(self.audit);audit['edits'][0]['text']=body
            with self.subTest(body=body),self.assertRaises(ValueError):apply_audit(self.draft,self.source,audit)

    def test_empty_timed_paragraph_cannot_pass_as_a_draft(self):
        with self.assertRaises(ValueError):draft_paragraphs('### T001 — Empty\n\n## General / Overall Notes\n* A point.')

    def test_supported_addition_is_general_and_empty_audit_is_identity(self):
        self.assertEqual(apply_audit(self.draft,self.source,{'edits':[],'additions':[]}),self.draft)
        short='### T001 — Sound\n\nOnly this impact needs lowering.'
        result=apply_audit(short,self.source,{'edits':[],'additions':[{'text':'The costumes are great.',
                  'source_quotes':['Overall the costumes are great.']}]})
        self.assertIn('## General / Overall Notes\n* The costumes are great.',result)

    def test_editable_spans_are_literal(self):
        for p in draft_paragraphs(self.draft):
            self.assertEqual(self.draft[p['start']:p['end']],p['text'])
