#!/usr/bin/env python3
"""Development-only synthetic QLoRA probe. Never an app provider or remote job."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import time


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def tokenized_supervision(tokenizer, messages, max_length):
    """Train on exactly the nonthinking inference prefix, masking its whole loss.

    Gemma's chat template inserts the empty thought channel only for a generation
    prompt. Encoding a complete assistant message then using the longer generation
    prefix's length as its mask would silently skip initial answer tokens.
    """
    if len(messages) < 2 or messages[-1]['role'] != 'assistant':
        raise ValueError('Expected a final assistant target')
    prefix = tokenizer.apply_chat_template(messages[:-1], tokenize=True, return_dict=False,
                                          add_generation_prompt=True, enable_thinking=False)
    answer = tokenizer.encode(messages[-1]['content'], add_special_tokens=False)
    if not answer:
        raise ValueError('Empty training answer')
    tokens = prefix + answer + [tokenizer.eos_token_id]
    if len(tokens) > max_length:
        raise ValueError('Training example would be truncated')
    return tokens, len(prefix)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model-manifest', type=Path, required=True)
    parser.add_argument('--data', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--iters', type=int, default=48)
    parser.add_argument('--layers', type=int, default=8)
    parser.add_argument('--learning-rate', type=float, default=0.00005)
    parser.add_argument('--seed', type=int, default=1701)
    parser.add_argument('--max-seq-length', type=int, default=1024)
    args = parser.parse_args()
    if not 1 <= args.iters <= 200 or not 1 <= args.layers <= 16:
        parser.error('Research run must have 1–200 steps and 1–16 layers')
    provenance = json.loads((args.data/'provenance.json').read_text())
    if provenance.get('synthetic') is not True or provenance.get('private_source_loaded') is not False or provenance.get('reference_loaded') is not False:
        raise ValueError('This probe requires synthetic-only data provenance')
    if args.output_dir.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError('Adapter weights must be stored outside the repository')
    args.output_dir.mkdir(parents=True, exist_ok=False)
    for key in ('HF_HUB_OFFLINE','TRANSFORMERS_OFFLINE','HF_HUB_DISABLE_TELEMETRY','HF_HUB_DISABLE_IMPLICIT_TOKEN'):
        os.environ[key] = '1'
    manifest = json.loads(args.model_manifest.read_text())
    model_dir = Path(manifest['local_dir'])
    for item in manifest['files']:
        path = model_dir/item['name']
        if path.stat().st_size != item['bytes'] or sha(path) != item['sha256']:
            raise ValueError('Base model hash mismatch')
    import mlx.core as mx
    import mlx.optimizers as optim
    import numpy as np
    from mlx.utils import tree_flatten
    from mlx_lm import load
    from mlx_lm.tuner.trainer import TrainingArgs, train
    from mlx_lm.tuner.utils import linear_to_lora_layers
    mx.random.seed(args.seed)
    np.random.seed(args.seed)
    model, tokenizer = load(str(model_dir), trust_remote_code=False)
    datasets = {}
    for split in ('train','valid'):
        rows = [json.loads(line) for line in (args.data/f'{split}.jsonl').read_text().splitlines()]
        datasets[split] = [tokenized_supervision(tokenizer, row['messages'], args.max_seq_length) for row in rows]
    model.freeze()
    lora = dict(rank=8,scale=8.0,dropout=0.0,
                keys=['self_attn.q_proj','self_attn.o_proj','mlp.gate_proj','mlp.up_proj','mlp.down_proj'])
    linear_to_lora_layers(model,args.layers,lora)
    trainable = dict(tree_flatten(model.trainable_parameters()))
    if not trainable or any(name.rsplit('.',1)[-1] not in {'lora_a','lora_b'} for name in trainable):
        raise ValueError('Only adapter leaves may be trainable')
    adapter_estimate = sum(value.nbytes for value in trainable.values())
    if manifest['bytes'] + adapter_estimate + 1_000_000 > 10_000_000_000:
        raise ValueError('Base plus estimated adapter exceeds 10 GB')
    config = dict(fine_tune_type='lora',num_layers=args.layers,lora_parameters=lora)
    (args.output_dir/'adapter_config.json').write_text(json.dumps(config,indent=2)+'\n')
    shutil.copyfile(__file__,args.output_dir/'training-runner.py')
    report = dict(base_model=manifest['repo'],base_revision=manifest['revision'],base_bytes=manifest['bytes'],
                  trainable_parameters=sum(v.size for v in trainable.values()),adapter_estimated_bytes=adapter_estimate,
                  iterations=args.iters,seed=args.seed,learning_rate=args.learning_rate,config=config,
                  private_source_used=False,reference_used=False,synthetic_targets_human_approved=False,
                  report_to=None,remote_inference=False,source_data=str(args.data.resolve()),
                  data_hashes={s:sha(args.data/f'{s}.jsonl') for s in datasets},
                  token_lengths={s:[len(x[0]) for x in rows] for s,rows in datasets.items()},
                  prompt_mask='exact nonthinking generation prefix; assistant JSON and EOS supervised')
    (args.output_dir/'run.json').write_text(json.dumps(report,indent=2)+'\n')
    print('TRAINABLE',report['trainable_parameters'],'ADAPTER_BYTES',adapter_estimate,flush=True)
    class LocalLog:
        def write(self,kind,values):
            with (args.output_dir/'metrics.jsonl').open('a') as log:
                log.write(json.dumps({'kind':kind,**values})+'\n')
            print(kind,json.dumps(values),flush=True)
        def on_train_loss_report(self,values): self.write('train',values)
        def on_val_loss_report(self,values): self.write('validation',values)
    started = time.monotonic()
    train(model,optim.Adam(learning_rate=args.learning_rate),datasets['train'],datasets['valid'],
          args=TrainingArgs(batch_size=1,iters=args.iters,val_batches=-1,steps_per_report=4,
                            steps_per_eval=16,steps_per_save=16,max_seq_length=args.max_seq_length,
                            adapter_file=str(args.output_dir/'adapters.safetensors'),grad_checkpoint=False),
          training_callback=LocalLog())
    report.update(elapsed_seconds=time.monotonic()-started,peak_memory_bytes=mx.get_peak_memory(),
                  adapter_sha256=sha(args.output_dir/'adapters.safetensors'),status='training_completed')
    export = args.output_dir/'inference'
    export.mkdir()
    for name in ('adapter_config.json','adapters.safetensors'):
        shutil.copyfile(args.output_dir/name,export/name)
    report['inference_payload_bytes']=sum(p.stat().st_size for p in export.iterdir())
    if report['base_bytes']+report['inference_payload_bytes'] > 10_000_000_000:
        raise ValueError('Final inference package exceeds 10 GB')
    (args.output_dir/'run.json').write_text(json.dumps(report,indent=2)+'\n')
    print('COMPLETE',json.dumps(report),flush=True)


if __name__ == '__main__':
    main()
