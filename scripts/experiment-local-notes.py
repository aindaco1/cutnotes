#!/usr/bin/env python3
"""Offline development comparison of local formatters; never a user provider."""
import argparse
import dataclasses
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import re
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cutnotes_core.grounded_notes import (
    MARKDOWN_INSTRUCTIONS, build_evidence, marked_transcript, projected_time_markers, render_marked_markdown,
)
from cutnotes_core.experimental_profiles import PROFILES
from cutnotes_core.grounded_audit import AUDIT_INSTRUCTIONS, draft_paragraphs, apply_audit
from cutnotes_core.experimental_budget import budget_processor, checked_budget_answer, text_only_bias
from cutnotes_core.source_decisions import DECISION_INSTRUCTIONS, BODY_INSTRUCTIONS, parse_decisions, parse_body_contract

for key in ('HF_HUB_OFFLINE', 'TRANSFORMERS_OFFLINE', 'HF_HUB_DISABLE_TELEMETRY', 'HF_HUB_DISABLE_IMPLICIT_TOKEN'):
    os.environ[key] = '1'


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(8*1024*1024), b''):
            h.update(block)
    return h.hexdigest()


def final_text(raw, family):
    if family == 'gemma':
        if '<channel|>' in raw:
            return raw.split('<channel|>', 1)[1].strip()
        if '<|channel>thought' in raw:
            raise ValueError('No final response after Gemma reasoning')
    else:
        if '</think>' in raw:
            return raw.split('</think>', 1)[1].strip()
        if '<think>' in raw:
            raise ValueError('No final response after Qwen reasoning')
    return raw.strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model-manifest', type=Path, required=True)
    parser.add_argument('--family', choices=['gemma', 'qwen3'], required=True)
    parser.add_argument('--transcript', type=Path, required=True)
    parser.add_argument('--title', required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--seeds', type=int, nargs='+', default=[42])
    parser.add_argument('--thinking', action='store_true')
    parser.add_argument('--thinking-budget', type=int, help='Experimental forced thought closure; Gemma drafting only')
    parser.add_argument('--max-attempts', type=int, choices=[1,2], default=2)
    parser.add_argument('--source-decisions', action='store_true', help='Extract a small source-first reading aid before drafting')
    parser.add_argument('--body-contract', action='store_true', help='Use strict JSON note bodies with program-owned headings')
    parser.add_argument('--body-order', choices=['source','general-first-reverse'], default='source',
                        help='Research writing order; renderer always restores source chronology')
    parser.add_argument('--text-only-tokens', action='store_true', help='Mask unused special tokens; keep EOS and requested thought channels')
    parser.add_argument('--replace-time-spans', action='store_true', help='Replace verified spoken times with markers in the writing input')
    parser.add_argument('--examples', type=Path, help='Synthetic source/target demonstrations; requires body contract')
    parser.add_argument('--temperature', type=float, help='Explicit research override; default follows model guidance')
    parser.add_argument('--adapter-path', type=Path, help='Local research adapter; base plus adapter must fit size ceiling')
    parser.add_argument('--max-tokens', type=int, default=8192)
    parser.add_argument('--profile', choices=PROFILES, default='baseline')
    parser.add_argument('--audit', action='store_true', help='Request source-quoted amendments with a separate review pass')
    parser.add_argument('--audit-mode', choices=['reasoning','direct'], default='reasoning')
    parser.add_argument('--draft-run', type=Path, help='Audit an existing successful run on the same transcript; use one seed')
    parser.add_argument('--skip-jev', action='store_true', required=True, help='Private experiment: no remote evaluator is called')
    args = parser.parse_args()
    if args.examples and (not args.body_contract or args.audit or args.source_decisions):
        parser.error('--examples requires the separate body-contract drafting experiment')
    if args.body_order != 'source' and not args.body_contract:
        parser.error('--body-order requires --body-contract')
    if args.temperature is not None and not 0 <= args.temperature <= 2:
        parser.error('Temperature must be between zero and two')
    if args.thinking_budget is not None and (args.family != 'gemma' or not args.thinking or args.audit
                                             or not 0 < args.thinking_budget < args.max_tokens):
        parser.error('--thinking-budget requires Gemma thinking, no audit, and a positive budget below max tokens')
    if args.audit and args.family != 'gemma':
        parser.error('This audit experiment currently uses Gemma only')
    if args.draft_run and (not args.audit or len(args.seeds) != 1):
        parser.error('--draft-run requires --audit and exactly one seed')
    if args.source_decisions and (args.draft_run or args.audit):
        parser.error('--source-decisions is a separate drafting experiment')
    if args.body_contract and (args.draft_run or args.audit):
        parser.error('--body-contract is separate from audit experiments')
    args.output_dir.mkdir(parents=True, exist_ok=False)
    snapshot = args.output_dir / 'implementation'
    snapshot.mkdir()
    for path in [Path(__file__), ROOT/'cutnotes_core/grounded_notes.py', ROOT/'cutnotes_core/formatting.py',
                 ROOT/'cutnotes_core/experimental_profiles.py']:
        shutil.copyfile(path, snapshot/path.name)
    shutil.copyfile(ROOT/'cutnotes_core/grounded_audit.py', snapshot/'grounded_audit.py')
    shutil.copyfile(ROOT/'cutnotes_core/experimental_budget.py', snapshot/'experimental_budget.py')
    shutil.copyfile(ROOT/'cutnotes_core/source_decisions.py', snapshot/'source_decisions.py')
    manifest = json.loads(args.model_manifest.read_text())
    model_dir = Path(manifest['local_dir'])
    if manifest['bytes'] > 10_000_000_000:
        raise ValueError('Model payload exceeds 10 decimal GB')
    for item in manifest['files']:
        path = model_dir/item['name']
        if path.stat().st_size != item['bytes'] or sha(path) != item['sha256']:
            raise ValueError('Model file hash mismatch: ' + item['name'])
    shutil.copyfile(args.model_manifest, args.output_dir/'model-manifest.json')
    source_hash = sha(args.transcript)
    source = args.transcript.read_text()
    evidence = build_evidence(source)
    (args.output_dir/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n')
    payload = projected_time_markers(source,evidence) if args.replace_time_spans else marked_transcript(source,evidence)
    (args.output_dir/'writing-input.txt').write_text(payload)
    instructions = BODY_INSTRUCTIONS if args.body_contract else PROFILES[args.profile]
    if args.body_order == 'general-first-reverse':
        instructions += '\nWriting order: output the general array FIRST, collecting all independent and film-wide points. Then output the timed object with its keys in REVERSE source order (last T marker first). Apply later qualifications when you reach an earlier note. The program restores chronological order for the reader. Do not repeat general ideas in timed bodies.'
    example_messages=[]
    if args.examples:
        example_data=json.loads(args.examples.read_text())
        if not isinstance(example_data,list) or not 1 <= len(example_data) <= 8:
            raise ValueError('Expected one to eight demonstration records')
        for example in example_data:
            if example['source'].strip() == source.strip():
                raise ValueError('Evaluation source cannot also be a demonstration')
            example_evidence=build_evidence(example['source'])
            target=example['target']
            if args.body_order == 'general-first-reverse':
                target={'general':target['general'],'timed':dict(reversed(list(target['timed'].items())))}
            answer=json.dumps(target,ensure_ascii=False)
            parse_body_contract(answer,example_evidence)
            example_messages.extend([{'role':'user','content':projected_time_markers(example['source'],example_evidence)},
                                     {'role':'assistant','content':answer}])
        shutil.copyfile(args.examples,args.output_dir/'demonstrations.json')
    sampling = dict(temp=1.0,top_p=0.95,top_k=64) if args.family == 'gemma' else dict(
        temp=0.6 if args.thinking else 0.7,top_p=0.95 if args.thinking else 0.8,top_k=20)
    if args.temperature is not None:sampling['temp']=args.temperature
    import mlx.core as mx
    from mlx_lm import load, stream_generate
    from mlx_lm.sample_utils import make_sampler, make_logits_processors
    started = time.monotonic()
    adapter_bytes=0
    if args.adapter_path:
        if not args.adapter_path.is_dir():raise ValueError('Adapter directory does not exist')
        adapter_bytes=sum(p.stat().st_size for p in args.adapter_path.rglob('*') if p.is_file())
        if manifest['bytes']+adapter_bytes > 10_000_000_000:raise ValueError('Model plus adapter exceeds 10 GB')
        (args.output_dir/'adapter-manifest.json').write_text(json.dumps({'path':str(args.adapter_path.resolve()),'bytes':adapter_bytes,
            'files':[{'name':str(p.relative_to(args.adapter_path)),'sha256':sha(p),'bytes':p.stat().st_size} for p in args.adapter_path.rglob('*') if p.is_file()]},indent=2)+'\n')
    model, tokenizer = load(str(model_dir), trust_remote_code=False,
                            adapter_path=str(args.adapter_path) if args.adapter_path else None)
    load_seconds = time.monotonic()-started
    print('LOADED',manifest['name'],round(load_seconds,2),flush=True)
    failed = False
    for seed in args.seeds:
        out = args.output_dir/f'seed-{seed}'
        out.mkdir(exist_ok=False)
        trace=[]
        request_payload=payload
        report=dict(schema_version='cutnotes.local-notes.experiment.v1',model=manifest['repo'],
                    revision=manifest['revision'],model_bytes=manifest['bytes'],family=args.family,
                    source_sha256=source_hash,reference_supplied=False,semantic_correctness_proven=False,
                    seed=seed,thinking=args.thinking,sampling=sampling,max_tokens=args.max_tokens,
                    thinking_budget=args.thinking_budget,max_attempts=args.max_attempts,
                    source_decisions=args.source_decisions,
                    body_contract=args.body_contract,
                    body_order=args.body_order,
                    text_only_tokens=args.text_only_tokens,
                    replace_time_spans=args.replace_time_spans,
                    example_count=len(example_messages)//2,examples_sha256=sha(args.examples) if args.examples else None,
                    adapter_bytes=adapter_bytes,adapter_path=str(args.adapter_path) if args.adapter_path else None,
                    profile=args.profile,instructions_sha256=hashlib.sha256(instructions.encode()).hexdigest(),
                    audit=args.audit,audit_mode=args.audit_mode,
                    load_seconds=load_seconds,private=True,remote_inference=False,remote_evaluator=False,
                    runner_sha256=sha(Path(__file__)),core_sha256=sha(ROOT/'cutnotes_core/grounded_notes.py'),
                    versions={p:importlib.metadata.version(p) for p in ['mlx','mlx-lm','transformers']})
        run_start=time.monotonic()
        def generate(stage, system, user, thinking, token_limit=None, use_budget=True):
                mx.random.seed(seed)
                mx.reset_peak_memory()
                messages=[{'role':'system','content':system}]+(example_messages if stage.startswith('draft-') else [])+[
                    {'role':'user','content':user if isinstance(user,str) else json.dumps(user,ensure_ascii=False)}]
                prompt=tokenizer.apply_chat_template(messages,tokenize=True,add_generation_prompt=True,enable_thinking=thinking)
                start=time.monotonic()
                pieces=[]
                last=None
                processor,state = budget_processor(tokenizer,len(prompt),args.thinking_budget,
                                                  answer_prefix='{' if args.body_contract else '') if args.thinking_budget and use_budget else (None,None)
                bias=text_only_bias(tokenizer,thinking) if args.text_only_tokens else {}
                processors=make_logits_processors(logit_bias=bias) if bias else []
                if processor:processors.append(processor)
                for n,response in enumerate(stream_generate(model,tokenizer,prompt=prompt,max_tokens=token_limit or args.max_tokens,
                                                           sampler=make_sampler(**sampling),
                                                           logits_processors=processors or None),1):
                    pieces.append(response.text)
                    last=response
                    if n%1024 == 0:
                        print('GENERATING',seed,stage,n,round(time.monotonic()-start,1),flush=True)
                raw=''.join(pieces)
                stats={f.name:getattr(last,f.name) for f in dataclasses.fields(last) if f.name not in {'logprobs','text'}}
                row=dict(stage=stage,thinking=thinking,messages=messages,raw=raw,statistics=stats,
                         max_tokens=token_limit or args.max_tokens,
                         masked_special_token_count=len(bias),
                         thought_closure_forced=state.forced if state else False,
                         forced_answer_prefix='{' if state and args.body_contract else None,
                         elapsed_seconds=time.monotonic()-start,mlx_peak_memory_bytes=mx.get_peak_memory())
                trace.append(row)
                (out/'trace.json').write_text(json.dumps(trace,indent=2)+'\n')
                if stats['finish_reason'] != 'stop':
                    raise ValueError('Generation exhausted its bounded token budget')
                return checked_budget_answer(raw,expected_prefix='{' if args.body_contract else '## Timestamp Notes\n') if state else final_text(raw,args.family)
        try:
            if args.source_decisions:
                source_rows=[{'id':s['id'],'text':s['text']} for s in evidence['sources']]
                raw_decisions=generate('source-decisions',DECISION_INSTRUCTIONS,source_rows,False,768,False)
                (out/'source-decisions.txt').write_text(raw_decisions+'\n')
                decisions=parse_decisions(raw_decisions,evidence)
                (out/'source-decisions.json').write_text(json.dumps(decisions,indent=2)+'\n')
                report['source_decision_count']=len(decisions)
                request_payload=payload+'\n\nTentative source-reading annotations. Check these against the full source; they are not new evidence:\n'+json.dumps(decisions,ensure_ascii=False)
            if args.draft_run:
                previous=json.loads((args.draft_run/'report.json').read_text())
                if previous['source_sha256'] != source_hash or previous['status'] != 'draft_for_review':
                    raise ValueError('Reused draft must be a successful run on this exact source')
                draft_path=sorted(args.draft_run.glob('candidate-*.md'))[-1]
                candidate=draft_path.read_text().strip()
                report.update(reused_draft_run=str(args.draft_run.resolve()),draft_sha256=sha(draft_path),
                              reused_draft_seconds=previous['elapsed_seconds'],draft_model=previous['model'])
                notes=render_marked_markdown(args.title,candidate,evidence)
                (out/'candidate-reused.md').write_text(candidate+'\n')
            else:
                for attempt in range(args.max_attempts):
                    candidate=generate(f'draft-{attempt+1}',instructions,request_payload,args.thinking)
                    if args.body_contract:
                        (out/f'body-contract-{attempt+1}.json.txt').write_text(candidate+'\n')
                        candidate=parse_body_contract(candidate,evidence)
                    (out/f'candidate-{attempt+1}.md').write_text(candidate+'\n')
                    try:
                        notes=render_marked_markdown(args.title,candidate,evidence)
                        break
                    except ValueError as error:
                        if attempt+1 == args.max_attempts:
                            raise
                        request_payload=payload+f'\n\nPrevious response:\n{candidate}\nRepair this structural issue: {error}'
            (out/'draft-notes.md').write_text(notes)
            if args.audit:
                times={t['id']:'–'.join(t['values']) for t in evidence['times']}
                paragraphs=[{'id':p['id'],'location':times.get(p['id']),'text':p['text']} for p in draft_paragraphs(candidate)]
                request={'source_transcript':source,'draft_paragraphs':paragraphs}
                for attempt in range(2):
                    raw_audit=generate(f'audit-{attempt+1}',AUDIT_INSTRUCTIONS,request,args.audit_mode=='reasoning')
                    (out/f'audit-{attempt+1}.txt').write_text(raw_audit+'\n')
                    try:
                        audit=json.loads(re.sub(r'^```(?:json)?\s*|\s*```$','',raw_audit.strip()))
                        revised=apply_audit(candidate,source,audit)
                        notes=render_marked_markdown(args.title,revised,evidence)
                        (out/'audit.json').write_text(json.dumps(audit,indent=2)+'\n')
                        (out/'candidate-reviewed.md').write_text(revised+'\n')
                        report.update(audit_edits=len(audit['edits']),audit_additions=len(audit['additions']),
                                      audit_source_quotes_valid=True)
                        break
                    except (ValueError,TypeError,KeyError) as error:
                        if attempt:
                            raise
                        request.update(previous_response=raw_audit,structural_error=str(error))
            (out/'notes.md').write_text(notes)
            report.update(status='draft_for_review',timestamp_label_validation='passed',
                          sentence_citation_coverage='not_measured',output_sha256=sha(out/'notes.md'))
        except Exception as error:
            report.update(status='failed',error=str(error))
        report.update(elapsed_seconds=time.monotonic()-run_start,source_unchanged=sha(args.transcript)==source_hash)
        (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
        print('RESULT',seed,json.dumps(report),flush=True)
        failed = failed or report['status'] == 'failed'
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
