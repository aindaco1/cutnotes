"""Conservative review aids, never a semantic pass/fail classifier."""
import re
from .grounded_notes import build_evidence
from .grounded_audit import draft_paragraphs

_REVISION = re.compile(r"\b(?:actually|on second thought|thinking about it|only mean|so maybe|maybe\s+(?:maybe\s+)?just|particular one|still mean|doesn['’]t change)\b",re.I)
_QUALIFICATION = re.compile(r"\b(?:maybe|might|unless|though|if|not sure|don['’]t know|weren['’]t sure|worried|afraid)\b",re.I)
_INDEPENDENT = re.compile(r"\b(?:elsewhere|several (?:places|parts)|different parts|separate (?:pickup|idea|shoot)|independent)\b",re.I)
_BROAD = re.compile(r"\b(?:all|every|throughout|whole|one (?:consistent|kind|type))\b",re.I)
_DIRECTIVE = re.compile(r"\b(?:should|need|keep|use|make|reduce|lower|raise|decide|prefer|want)\b",re.I)


def review_packet(source, candidate):
    evidence = build_evidence(source)
    sources = evidence['sources']
    cards = []
    for i, unit in enumerate(sources):
        kinds = []
        if _REVISION.search(unit['text']):
            kinds.append('possible_revision_or_reaffirmation')
        if _INDEPENDENT.search(unit['text']):
            kinds.append('independent_scope_check')
        # A time mention plus its next two sentences is context for a reader,
        # not a claim that every adjacent sentence belongs at that time.
        context = sources[i:min(i+3,len(sources))]
        if unit['time_ids'] and any(_QUALIFICATION.search(s['text']) for s in context):
            kinds.append('timed_qualification_check')
        if not kinds:
            continue
        start = unit['start']; end = context[-1]['end']
        cards.append({'source_id':unit['id'],'kinds':kinds,'start':start,'end':end,
                      'quote':source[start:end], 'explicit_time_ids':unit['time_ids'],
                      'context_assignment_proven':False})
    broad = [{'paragraph_id':p['id'],'text':p['text']} for p in draft_paragraphs(candidate)
             if _BROAD.search(p['text']) and _DIRECTIVE.search(p['text'])]
    return {'schema_version':'cutnotes.meaning-review.experimental.v1','status':'human_review_required',
            'semantic_correctness_proven':False,'detected_error_count':None,
            'limitations':'Literal cue detection only. Cards can be irrelevant or already handled. Missing cards do not establish fidelity. Nearby source context is not a validated note assignment.',
            'source_cards':cards,'broad_draft_statements_to_check':broad}


def render_review_packet(packet):
    lines=['# Meaning review checklist','',
           'These are source passages to check, not automatically detected errors. A person still needs to compare source and notes.',
           '', '## Broad statements in the draft','']
    for item in packet['broad_draft_statements_to_check']:
        lines.extend(['### '+item['paragraph_id'],item['text'],''])
    if not packet['broad_draft_statements_to_check']:
        lines.extend(['No broad statement matched the literal patterns. This is not an approval.',''])
    lines.extend(['## Source passages to review',''])
    for card in packet['source_cards']:
        lines.extend(['### '+card['source_id']+' — '+', '.join(k.replace('_',' ') for k in card['kinds']),
                      '> '+card['quote'].strip().replace('\n','\n> '),''])
    lines.extend(['Nearby sentences are included as context; their placement in a timed note has not been established.',''])
    return '\n'.join(lines)
