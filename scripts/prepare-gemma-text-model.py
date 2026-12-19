#!/usr/bin/env python3
"""Repack a local Gemma MLX checkpoint without audio/vision tensors.

No download, quantization or model execution. The output is development-only.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import tempfile


def digest_region(file, length, output=None):
    h = hashlib.sha256()
    while length:
        chunk = file.read(min(length, 8 * 1024 * 1024))
        if not chunk:
            raise ValueError('Truncated tensor data')
        length -= len(chunk)
        h.update(chunk)
        if output:
            output.write(chunk)
    return h.hexdigest()


def pack(source, destination, *, revision, maximum_bytes=5_000_000_000):
    source, destination = Path(source), Path(destination)
    if destination.exists():
        raise FileExistsError('Refusing to replace an existing model package')
    config = json.loads((source / 'config.json').read_text())
    if config.get('model_type') != 'gemma4':
        raise ValueError('Expected a Gemma 4 MLX wrapper configuration')
    weights = source / 'model.safetensors'
    with weights.open('rb') as f:
        header_length = struct.unpack('<Q', f.read(8))[0]
        if header_length > 64 * 1024 * 1024:
            raise ValueError('Oversized safetensors header')
        header = json.loads(f.read(header_length))
    selected = {k: v for k, v in header.items() if k.startswith('language_model.')}
    if not selected:
        raise ValueError('No language tensors found')
    new, offset = {}, 0
    for name, item in selected.items():
        start, end = item['data_offsets']
        if not (0 <= start <= end <= weights.stat().st_size - 8 - header_length):
            raise ValueError('Invalid tensor offsets')
        new[name] = {**item, 'data_offsets': [offset, offset + end - start]}
        offset += end - start
    encoded = json.dumps(new, separators=(',', ':')).encode()
    encoded += b' ' * (-len(encoded) % 8)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.gemma-text-', dir=destination.parent) as temp:
        staging = Path(temp) / 'package'
        staging.mkdir()
        hashes = {}
        with weights.open('rb') as f, (staging / 'model.safetensors').open('xb') as g:
            g.write(struct.pack('<Q', len(encoded)))
            g.write(encoded)
            for name, item in selected.items():
                start, end = item['data_offsets']
                f.seek(8 + header_length + start)
                hashes[name] = digest_region(f, end-start, g)
        with (staging / 'model.safetensors').open('rb') as f:
            for name, item in new.items():
                start, end = item['data_offsets']
                f.seek(8 + len(encoded) + start)
                if digest_region(f, end-start) != hashes[name]:
                    raise ValueError('Retained tensor changed: ' + name)
        for name in ('config.json', 'tokenizer.json', 'tokenizer_config.json', 'chat_template.jinja', 'generation_config.json'):
            shutil.copyfile(source / name, staging / name)
        index = {'metadata': {'total_size': offset}, 'weight_map': {k: 'model.safetensors' for k in new}}
        (staging / 'model.safetensors.index.json').write_text(json.dumps(index, indent=2) + '\n')
        (staging / 'README.md').write_text(
            '# Gemma 4 text-only MLX research package\n\n'
            'Only language_model tensors were retained byte-for-byte, without requantization. '
            'Audio/vision tensors and processor configuration were omitted. Tokenizer and model configuration are unchanged. '
            'Use the MLX-LM gemma4 text wrapper; generic multimodal Transformers loading is not supported. '
            'Local research artifact, not a published release. Preserve upstream attribution and resolve licensing metadata before redistribution.\n')
        files = []
        for path in sorted(staging.iterdir()):
            with path.open('rb') as f:
                files.append({'name': path.name, 'bytes': path.stat().st_size,
                              'sha256': digest_region(f, path.stat().st_size)})
        manifest = {'source_revision': revision, 'tensor_count': len(new), 'tensor_bytes': offset,
                    'all_retained_tensors_byte_identical': True, 'files': files, 'tensor_sha256': hashes}
        (staging / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
        size = sum(p.stat().st_size for p in staging.iterdir())
        if size > maximum_bytes:
            raise ValueError(f'Text-only package exceeds size limit: {size} bytes')
        staging.rename(destination)
    return {'path': str(destination), 'package_bytes': size, 'tensor_count': len(new)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--revision', required=True)
    args = parser.parse_args()
    print(json.dumps(pack(args.source, args.output, revision=args.revision), indent=2))
