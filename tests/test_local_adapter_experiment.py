"""Prevent a real Gemma training-mask mismatch without loading weights."""
from pathlib import Path
import runpy
import unittest

tokenized_supervision = runpy.run_path(str(Path(__file__).resolve().parents[1]/'scripts/experiment-local-adapter.py'))['tokenized_supervision']


class Tokenizer:
    eos_token_id = 99
    def apply_chat_template(self,messages,**kwargs):
        assert messages[-1]['role']=='user'
        assert kwargs==dict(tokenize=True,return_dict=False,add_generation_prompt=True,enable_thinking=False)
        return [1,2,3,4,5]  # Includes the nonthinking channel prefix.
    def encode(self,text,**kwargs):
        assert kwargs==dict(add_special_tokens=False)
        return [10,11] if text else []


class AdapterSupervisionTests(unittest.TestCase):
    def test_masks_exact_inference_prefix_without_skipping_answer(self):
        tokens,offset=tokenized_supervision(Tokenizer(),[{'role':'user','content':'source'},{'role':'assistant','content':'{}'}],8)
        self.assertEqual(tokens[:offset],[1,2,3,4,5])
        self.assertEqual(tokens[offset:],[10,11,99])
    def test_rejects_truncation_instead_of_silently_losing_target(self):
        with self.assertRaisesRegex(ValueError,'truncated'):
            tokenized_supervision(Tokenizer(),[{'role':'user','content':'source'},{'role':'assistant','content':'{}'}],7)
    def test_rejects_empty_answer(self):
        with self.assertRaisesRegex(ValueError,'Empty'):
            tokenized_supervision(Tokenizer(),[{'role':'user','content':'source'},{'role':'assistant','content':''}],8)
