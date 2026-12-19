#!/usr/bin/env python3
"""Private offline Gemma experiment; no provider registration or remote judging."""
import argparse
import dataclasses
import hashlib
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
    build_evidence, parse_source_ids, parse_remainder, validate_plan, render_notes,
    SELECT_TIME_INSTRUCTIONS, SELECT_REMAINDER_INSTRUCTIONS, EDIT_INSTRUCTIONS, DOCUMENT_INSTRUCTIONS,
    MARKDOWN_INSTRUCTIONS, marked_transcript, render_marked_markdown,
)
from cutnotes_core.editorial_edits import evidence_for

for key in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_HUB_DISABLE_TELEMETRY", "HF_HUB_DISABLE_IMPLICIT_TOKEN"):
    os.environ[key] = "1"


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for data in iter(lambda: f.read(8 * 1024 * 1024), b''):
            h.update(data)
    return h.hexdigest()


def final_text(raw):
    if '<channel|>' in raw:
        return raw.split('<channel|>', 1)[1].strip()
    if '<|channel>thought' in raw:
        raise ValueError('Generation ended before a final response')
    return raw.strip()


def json_response(text):
    text = re.sub(r'^```(?:json)?\s*|\s*```$', '', text.strip())
    return json.loads(text)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model-dir', type=Path, required=True)
    p.add_argument('--transcript', type=Path, required=True)
    p.add_argument('--title', required=True)
    p.add_argument('--output-dir', type=Path, required=True)
    p.add_argument('--seed', type=int, default=42)
    p.add_argument('--thinking', action='store_true', help='Enable bounded Gemma reasoning for selection and editing')
    strategy = p.add_mutually_exclusive_group(required=True)
    strategy.add_argument('--whole-document', action='store_true', help='Research variant: generate JSON notes in one request; report citation coverage gaps')
    strategy.add_argument('--marked-markdown', action='store_true', help='Use a lightly annotated transcript and source-owned time labels')
    strategy.add_argument('--per-note', action='store_true', help='Research variant: select sources and edit one note at a time; observed grouping failures')
    p.add_argument('--temperature', type=float, default=0.2)
    p.add_argument('--skip-jev', action='store_true', help='Explicit private-run declaration; private sources never go to Jev')
    args = p.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=False)
    snapshot = args.output_dir / 'implementation'
    snapshot.mkdir()
    for source in [Path(__file__), ROOT / 'cutnotes_core/grounded_notes.py', ROOT / 'cutnotes_core/formatting.py']:
        shutil.copyfile(source, snapshot / source.name)
    source_hash = sha(args.transcript)
    text = args.transcript.read_text()
    evidence = build_evidence(text)
    (args.output_dir / 'evidence.json').write_text(json.dumps(evidence, indent=2) + '\n')
    # Verify the local package manifest before loading. No download is possible.
    manifest = json.loads((args.model_dir / 'manifest.json').read_text())
    for item in manifest['files']:
        path = args.model_dir / item['name']
        if path.stat().st_size != item['bytes'] or sha(path) != item['sha256']:
            raise ValueError('Model package hash mismatch: ' + item['name'])
    size = sum(f.stat().st_size for f in args.model_dir.iterdir() if f.is_file())
    if size > 5_000_000_000:
        raise ValueError('This experimental package must remain under 5 GB')
    import mlx.core as mx
    from mlx_lm import load, stream_generate
    from mlx_lm.sample_utils import make_sampler
    start = time.monotonic()
    model, tokenizer = load(str(args.model_dir), trust_remote_code=False)
    load_seconds = time.monotonic() - start
    trace = []

    def generate(stage, instructions, payload, thinking=None, max_tokens=None):
        thinking = args.thinking if thinking is None else thinking
        mx.random.seed(args.seed)
        messages = [{'role': 'system', 'content': instructions},
                    {'role': 'user', 'content': payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)}]
        prompt = tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=True, enable_thinking=thinking)
        started = time.monotonic()
        response = None
        chunks = []
        for response in stream_generate(model, tokenizer, prompt=prompt,
                                        max_tokens=(8192 if thinking else (max_tokens or 1024)),
                                        sampler=make_sampler(temp=args.temperature, top_p=0.95, top_k=64)):
            chunks.append(response.text)
        raw = ''.join(chunks)
        stats = {f.name: getattr(response, f.name) for f in dataclasses.fields(response) if f.name not in {'text', 'logprobs'}}
        row = dict(stage=stage, instructions=instructions, payload=payload, raw=raw,
                   thinking=thinking, temperature=args.temperature, seed=args.seed,
                   elapsed_seconds=time.monotonic()-started, statistics=stats)
        trace.append(row)
        (args.output_dir / 'trace.json').write_text(json.dumps(trace, indent=2) + '\n')
        if stats['finish_reason'] != 'stop':
            raise ValueError(stage + ': incomplete generation')
        print(stage, round(row['elapsed_seconds'], 2), 'seconds', flush=True)
        return final_text(raw)

    report = dict(schema_version='cutnotes.gemma-grounded.experiment.v4', private=True,
                  source_sha256=source_hash, model_bytes=size, load_seconds=load_seconds,
                  seed=args.seed, thinking=args.thinking, whole_document=args.whole_document,
                  marked_markdown=args.marked_markdown, temperature=args.temperature,
                  reference_supplied=False, semantic_correctness_proven=False,
                  runner_sha256=sha(Path(__file__)), core_sha256=sha(ROOT / 'cutnotes_core/grounded_notes.py'))
    started = time.monotonic()
    if args.marked_markdown:
        try:
            payload = marked_transcript(text, evidence)
            for attempt in range(2):
                raw = generate(f'markdown-{attempt+1}', MARKDOWN_INSTRUCTIONS, payload, max_tokens=8192)
                (args.output_dir / f'candidate-{attempt+1}.md').write_text(raw + '\n')
                try:
                    markdown = render_marked_markdown(args.title, raw, evidence)
                    break
                except ValueError as error:
                    if attempt:
                        raise
                    payload += f'\n\nPrevious response:\n{raw}\nRepair this structural issue: {error}'
            (args.output_dir / 'notes.md').write_text(markdown)
            report.update(status='draft_for_review', timestamp_label_validation='passed',
                          sentence_citation_coverage='not_measured', output_sha256=sha(args.output_dir / 'notes.md'))
        except Exception as error:
            report.update(status='failed', error=str(error))
        report.update(elapsed_seconds=time.monotonic()-started, source_unchanged=sha(args.transcript)==source_hash)
        (args.output_dir / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
        print(json.dumps(report, indent=2))
        return 0 if report['status'] == 'draft_for_review' else 1
    if args.whole_document:
        try:
            payload = {'locations': evidence['times'], 'source_sentences': evidence['sources']}
            for attempt in range(2):
                raw = generate(f'document-{attempt+1}', DOCUMENT_INSTRUCTIONS, payload, max_tokens=8192)
                try:
                    result = json_response(raw)
                    plan = {'notes': result['notes'], 'exclusions': []}
                    bodies = [n['text'] for n in plan['notes']]
                    # Missing citations remain visible review warnings. They do
                    # not certify that the paragraph omitted or retained meaning.
                    markdown = render_notes(args.title, plan, bodies, evidence, require_coverage=False)
                    break
                except (ValueError, KeyError, TypeError) as error:
                    if attempt:
                        raise
                    payload.update(previous_response=raw, repair_issue=str(error))
            (args.output_dir / 'final-plan.json').write_text(json.dumps(plan, indent=2) + '\n')
            (args.output_dir / 'notes.md').write_text(markdown)
            gaps = validate_plan(plan, evidence)
            report.update(status='draft_for_review', notes=len(bodies), citation_coverage_issues=gaps,
                          structural_validation='passed_except_reported_citation_gaps' if gaps else 'passed',
                          output_sha256=sha(args.output_dir / 'notes.md'))
        except Exception as error:
            report.update(status='failed', error=str(error))
        report.update(elapsed_seconds=time.monotonic()-started, source_unchanged=sha(args.transcript)==source_hash)
        (args.output_dir / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
        print(json.dumps(report, indent=2))
        return 0 if report['status'] == 'draft_for_review' else 1
    try:
        sources = {s['id']: s for s in evidence['sources']}
        times = {t['id']: t for t in evidence['times']}
        transcript_lines = '\n'.join(f"{s['id']}: {s['text']}" for s in evidence['sources'])
        plan = {'notes': [], 'exclusions': []}
        for cue in evidence['times']:
            if cue['reference']:
                continue
            required = {s['id'] for s in evidence['sources'] if cue['id'] in s['time_ids']}
            request = f"TARGET LOCATION: {json.dumps(cue)}\nIts own source IDs: {' '.join(sorted(required))}\n\nWHOLE REVIEW:\n{transcript_lines}"
            for attempt in range(2):
                raw = generate(f"select-{cue['id']}-{attempt+1}", SELECT_TIME_INSTRUCTIONS, request, max_tokens=512)
                try:
                    ids = parse_source_ids(raw, set(sources))
                    if not required.issubset(ids):
                        raise ValueError('Include the location source IDs: ' + ' '.join(sorted(required)))
                    break
                except ValueError as error:
                    if attempt:
                        raise
                    request += f'\nPrevious answer: {raw}\nProblem: {error}\nReturn corrected source IDs only.'
            plan['notes'].append({'location_id': cue['id'], 'source_ids': ids})
            (args.output_dir / 'selection-plan.json').write_text(json.dumps(plan, indent=2) + '\n')
        accounted = {s for note in plan['notes'] for s in note['source_ids']}
        for source in evidence['sources']:
            anchor = source['id']
            if anchor in accounted:
                continue
            unassigned = set(sources) - accounted
            groups = '\n'.join(f"N{i:03}: {n['location_id'] or 'GENERAL'} {' '.join(n['source_ids'])}" for i, n in enumerate(plan['notes'], 1))
            request = f"REQUESTED SOURCE: {anchor}\nUNASSIGNED: {' '.join(sorted(unassigned))}\nEXISTING NOTES:\n{groups}\n\nWHOLE REVIEW:\n{transcript_lines}"
            for attempt in range(2):
                raw = generate(f'remainder-{anchor}-{attempt+1}', SELECT_REMAINDER_INSTRUCTIONS, request, max_tokens=512)
                try:
                    selection = parse_remainder(raw, unassigned, anchor, len(plan['notes']))
                    break
                except ValueError as error:
                    if attempt:
                        raise
                    request += f'\nPrevious answer: {raw}\nProblem: {error}\nReturn one corrected line.'
            if selection['action'] == 'exclude':
                plan['exclusions'].append({'source_id': anchor, 'reason': selection['reason']})
            elif selection['action'] == 'general':
                plan['notes'].append({'location_id': None, 'source_ids': selection['source_ids']})
            else:
                plan['notes'][selection['note_index']]['source_ids'].extend(selection['source_ids'])
            accounted.update(selection['source_ids'])
            (args.output_dir / 'selection-plan.json').write_text(json.dumps(plan, indent=2) + '\n')
        for note in plan['notes']:
            note['source_ids'] = sorted(set(note['source_ids']), key=lambda s: sources[s]['start'])
        problems = validate_plan(plan, evidence)
        if problems:
            raise ValueError('; '.join(problems))
        bodies = []
        for i, note in enumerate(plan['notes'], 1):
            payload = {'focus_location': times.get(note['location_id']),
                       'source_sentences': [{'id': s, 'text': sources[s]['text'],
                                             'syntax_evidence': evidence_for(sources[s]['text'])} for s in note['source_ids']]}
            edited = None
            for attempt in range(2):
                raw_edit = generate(f'note-{i:02}-{attempt+1}', EDIT_INSTRUCTIONS, payload)
                try:
                    edited = json_response(raw_edit)
                    if not isinstance(edited, dict) or not all(isinstance(edited.get(k), str) and edited[k].strip() for k in ['title', 'text']):
                        raise ValueError('Return nonempty title and text strings')
                    if re.search(r'\b\d{1,3}:\d{2}\b', edited['text'] + edited['title']):
                        raise ValueError('Remove literal times from prose; the program supplies the time heading')
                    break
                except (ValueError, json.JSONDecodeError) as error:
                    if attempt:
                        raise
                    payload.update(previous_revision=raw_edit, structural_issue=str(error), repair='Return the corrected JSON from original source')
            body = edited['text']
            note['title'] = edited['title']
            bodies.append(body)
            (args.output_dir / 'bodies.json').write_text(json.dumps(bodies, indent=2) + '\n')
        markdown = render_notes(args.title, plan, bodies, evidence)
        (args.output_dir / 'final-plan.json').write_text(json.dumps(plan, indent=2) + '\n')
        (args.output_dir / 'notes.md').write_text(markdown)
        report.update(status='draft_for_review', output_sha256=sha(args.output_dir / 'notes.md'),
                      notes=len(bodies), structural_validation='passed', exclusions=plan['exclusions'])
    except Exception as error:
        report.update(status='failed', error=str(error))
    report.update(elapsed_seconds=time.monotonic()-started, source_unchanged=sha(args.transcript)==source_hash)
    (args.output_dir / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))
    return 0 if report['status'] == 'draft_for_review' else 1


if __name__ == '__main__':
    raise SystemExit(main())
