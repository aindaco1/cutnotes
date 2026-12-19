#!/usr/bin/env python3
"""Bounded, offline probes of individual notes. Never auto-accept their meaning."""
import argparse
import dataclasses
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from cutnotes_core.grounded_notes import build_evidence,marked_transcript
from cutnotes_core.experimental_budget import text_only_bias,budget_processor,checked_budget_answer
from cutnotes_core.focused_notes import FOCUSED_INSTRUCTIONS,validate_focused_body,topical_source_excerpt


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(8*1024*1024),b''):h.update(block)
    return h.hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model-manifest',type=Path,required=True)
    parser.add_argument('--transcript',type=Path,required=True)
    parser.add_argument('--output-dir',type=Path,required=True)
    parser.add_argument('--focus',nargs='+',required=True)
    parser.add_argument('--seeds',nargs='+',type=int,default=[42,43])
    parser.add_argument('--thinking-budget',type=int,default=0)
    parser.add_argument('--focus-id-only',action='store_true',help='Keep normalized times out of the model writing task')
    parser.add_argument('--topical-excerpts',action='store_true',help='Research literal keyword retrieval; context may be incomplete')
    parser.add_argument('--examples',type=Path,help='Synthetic demonstrations of one-note paragraphs')
    parser.add_argument('--skip-jev',action='store_true',required=True)
    args=parser.parse_args()
    if not 0 <= args.thinking_budget <= 1024:parser.error('Thinking budget must be between zero and 1024')
    args.output_dir.mkdir(parents=True,exist_ok=False)
    for key in ['HF_HUB_OFFLINE','TRANSFORMERS_OFFLINE','HF_HUB_DISABLE_TELEMETRY','HF_HUB_DISABLE_IMPLICIT_TOKEN']:
        os.environ[key]='1'
    manifest=json.loads(args.model_manifest.read_text())
    if manifest['bytes']>10_000_000_000:raise ValueError('Model exceeds size ceiling')
    model_dir=Path(manifest['local_dir'])
    for item in manifest['files']:
        path=model_dir/item['name']
        if path.stat().st_size!=item['bytes'] or sha(path)!=item['sha256']:raise ValueError('Model hash mismatch')
    source=args.transcript.read_text();source_hash=sha(args.transcript)
    evidence=build_evidence(source);times={t['id']:t for t in evidence['times']}
    examples=[]
    if args.examples:
        for item in json.loads(args.examples.read_text()):
            if item['source'].strip()==source.strip():raise ValueError('Evaluation source cannot be a demonstration')
            sample_evidence=build_evidence(item['source'])
            focus=item.get('focus_id',next(iter(item['target']['timed'])))
            sample=topical_source_excerpt(item['source'],sample_evidence,focus)
            body=validate_focused_body(item['target']['timed'][focus])
            examples.extend([{'role':'user','content':json.dumps({'focus_location':{'id':focus},'source_excerpts':sample},ensure_ascii=False)},
                             {'role':'assistant','content':body}])
        shutil.copyfile(args.examples,args.output_dir/'demonstrations.json')
    if any(f not in times for f in args.focus):raise ValueError('Unknown focus location')
    (args.output_dir/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n')
    shutil.copyfile(args.model_manifest,args.output_dir/'model-manifest.json')
    snapshot=args.output_dir/'implementation';snapshot.mkdir()
    for p in [Path(__file__),ROOT/'cutnotes_core/focused_notes.py',ROOT/'cutnotes_core/experimental_budget.py',ROOT/'cutnotes_core/grounded_notes.py']:
        shutil.copyfile(p,snapshot/p.name)
    import mlx.core as mx
    from mlx_lm import load,stream_generate
    from mlx_lm.sample_utils import make_sampler,make_logits_processors
    start=time.monotonic();model,tokenizer=load(str(model_dir),trust_remote_code=False);load_seconds=time.monotonic()-start
    bias=text_only_bias(tokenizer,args.thinking_budget>0);records=[];failed=False
    for seed in args.seeds:
        for focus in args.focus:
            mx.random.seed(seed);mx.reset_peak_memory()
            payload={'focus_location':{'id':focus} if args.focus_id_only else times[focus],
                     'complete_transcript':marked_transcript(source,evidence)}
            instructions=FOCUSED_INSTRUCTIONS
            if args.topical_excerpts:
                payload={'focus_location':{'id':focus},'source_excerpts':topical_source_excerpt(source,evidence,focus)}
                instructions=FOCUSED_INSTRUCTIONS.replace('Read the complete dictation','Read the supplied source excerpts')+'\nThese are literal excerpts selected by keyword overlap and nearby sentences. Context may be incomplete; preserve uncertainty and do not invent missing context.'
            messages=[{'role':'system','content':instructions}]+examples+[{'role':'user','content':json.dumps(payload,ensure_ascii=False)}]
            prompt=tokenizer.apply_chat_template(messages,tokenize=True,add_generation_prompt=True,enable_thinking=args.thinking_budget>0)
            print('START',seed,focus,flush=True);start=time.monotonic();pieces=[];last=None
            processors=make_logits_processors(logit_bias=bias)
            processor,state=budget_processor(tokenizer,len(prompt),args.thinking_budget) if args.thinking_budget else (None,None)
            if processor:processors.append(processor)
            for response in stream_generate(model,tokenizer,prompt=prompt,max_tokens=384+args.thinking_budget,sampler=make_sampler(temp=1.0,top_p=.95,top_k=64),logits_processors=processors):
                pieces.append(response.text);last=response
            raw=''.join(pieces)
            record={'seed':seed,'focus':focus,'messages':messages,'raw':raw,'elapsed_seconds':time.monotonic()-start,
                    'statistics':{f.name:getattr(last,f.name) for f in dataclasses.fields(last) if f.name not in {'logprobs','text'}},
                    'peak_memory_bytes':mx.get_peak_memory(),'semantic_correctness_proven':False,
                    'thought_closure_forced':state.forced if state else False}
            try:
                if last.finish_reason!='stop':raise ValueError('Note exhausted bounded output budget')
                answer=checked_budget_answer(raw,expected_prefix='') if state else raw
                record['body']=validate_focused_body(answer);record['status']='draft_for_review'
            except ValueError as error:
                record.update(status='failed',error=str(error));failed=True
            records.append(record)
            (args.output_dir/'probes.json').write_text(json.dumps(records,indent=2)+'\n')
            print('DONE',seed,focus,record['status'],round(record['elapsed_seconds'],1),flush=True)
    report={'schema_version':'cutnotes.focused-notes.experimental.v1','model':manifest['repo'],'revision':manifest['revision'],
            'source_sha256':source_hash,'source_unchanged':sha(args.transcript)==source_hash,'reference_supplied':False,
            'load_seconds':load_seconds,'thinking':bool(args.thinking_budget),'thinking_budget':args.thinking_budget,
            'focus_id_only':args.focus_id_only,'max_tokens_per_note':384+args.thinking_budget,'attempts_per_note':1,
            'topical_excerpts':args.topical_excerpts,'example_count':len(examples)//2,
            'sampling':{'temp':1.0,'top_p':.95,'top_k':64},'masked_special_tokens':len(bias),
            'versions':{p:importlib.metadata.version(p) for p in ['mlx','mlx-lm','transformers']},
            'probe_count':len(records),'structurally_completed':sum(r['status']=='draft_for_review' for r in records),
            'elapsed_seconds':sum(r['elapsed_seconds'] for r in records),'semantic_correctness_proven':False,
            'remote_inference':False,'remote_evaluator':False,'source_selection':('Literal keyword excerpts with four neighbors; completeness not guaranteed.' if args.topical_excerpts else 'Full transcript provided to every note; focus locations selected as known development failure points.')}
    (args.output_dir/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    return int(failed)


if __name__=='__main__':raise SystemExit(main())
