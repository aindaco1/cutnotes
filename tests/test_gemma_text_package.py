"""Tiny synthetic tensor files exercise immutable, bounded packaging."""
import json
from pathlib import Path
import runpy
import struct
import tempfile
import unittest

pack = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/prepare-gemma-text-model.py'))['pack']


class GemmaTextPackageTests(unittest.TestCase):
    def source(self, root):
        src = root / 'source'
        src.mkdir()
        header = {'language_model.model.weight': {'dtype': 'U8', 'shape': [4], 'data_offsets': [0, 4]},
                  'audio_tower.weight': {'dtype': 'U8', 'shape': [4], 'data_offsets': [4, 8]}}
        encoded = json.dumps(header).encode()
        (src / 'model.safetensors').write_bytes(struct.pack('<Q', len(encoded)) + encoded + b'keepdrop')
        for name in ['config.json', 'tokenizer.json', 'tokenizer_config.json', 'chat_template.jinja', 'generation_config.json']:
            (src / name).write_text('{"model_type":"gemma4"}' if name == 'config.json' else '{}')
        return src

    def test_preserves_language_bytes_and_removes_other_modalities(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); src = self.source(root)
            original = (src / 'model.safetensors').read_bytes()
            result = pack(src, root / 'packed', revision='synthetic')
            with (root / 'packed/model.safetensors').open('rb') as f:
                header = json.loads(f.read(struct.unpack('<Q', f.read(8))[0]))
                self.assertEqual(list(header), ['language_model.model.weight'])
                self.assertEqual(f.read(), b'keep')
            self.assertEqual((src / 'model.safetensors').read_bytes(), original)
            self.assertEqual(result['tensor_count'], 1)

    def test_size_failure_never_installs_partial_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); src = self.source(root); dest = root / 'packed'
            with self.assertRaisesRegex(ValueError, 'size limit'):
                pack(src, dest, revision='synthetic', maximum_bytes=1)
            self.assertFalse(dest.exists())

    def test_existing_package_is_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); src = self.source(root); dest = root / 'packed'
            dest.mkdir(); (dest / 'sentinel').write_text('original')
            with self.assertRaises(FileExistsError):
                pack(src, dest, revision='synthetic')
            self.assertEqual((dest / 'sentinel').read_text(), 'original')
