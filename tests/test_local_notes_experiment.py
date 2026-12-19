"""Final-answer boundaries for the development-only local-model comparison."""
from pathlib import Path
import runpy
import unittest

final_text = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/experiment-local-notes.py'))['final_text']


class LocalNotesExperimentTests(unittest.TestCase):
    def test_gemma_reasoning_is_not_exposed_as_notes(self):
        self.assertEqual(final_text('<|channel>thought\nprivate reasoning<channel|>Finished notes', 'gemma'), 'Finished notes')

    def test_qwen_reasoning_prefix_can_be_in_template_or_response(self):
        for text in ['<think>reasoning</think>\nFinished notes', 'reasoning</think>\nFinished notes']:
            self.assertEqual(final_text(text, 'qwen3'), 'Finished notes')

    def test_unfinished_reasoning_is_rejected(self):
        for family, text in [('gemma','<|channel>thought\nunfinished'),('qwen3','<think>unfinished')]:
            with self.subTest(family=family), self.assertRaises(ValueError):
                final_text(text, family)

    def test_plain_nonreasoning_output_is_preserved(self):
        for family in ['gemma','qwen3']:
            self.assertEqual(final_text('  Finished notes\n', family), 'Finished notes')
