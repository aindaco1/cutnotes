# Gemma 12B reliability research

This records the earlier reliability round. Subsequent synthetic adapter,
demonstration, writing-order, and bounded-reasoning results are documented in
[Gemma adaptation experiment](GEMMA_ADAPTATION_EXPERIMENT.md). Two adapters were
actually trained in that later round and rejected; their weights were removed.

The research checkpoint remains `mlx-community/gemma-4-12B-it-6bit`, revision
`2fe53aeb9b8686eefa543a60d6aa364c5b219aac`, with a verified 9,760,954,674-byte
payload. No adapter was trained and no base weights changed. Other comparison
model packages were removed at the user's request; manifests and results remain.

## Outcome

Shorter prompts, forced reasoning limits, structured bodies, source-ID planning,
and individual-note probes did not establish reliable meaning preservation.
The final input/formatting approach generated two full drafts in 36.7 and 32.6
seconds. They became structurally renderable after removing a duplicate rule
that rejected known source IDs already supported by the renderer. The original
failed reports and deterministic replay provenance remain separate. Neither
draft is semantically accepted: revisions, independent topics and qualifications
remain unreliable. Faster completion is not content acceptance.

The new, messier synthetic scope example also retained a superseded broad rule.
A reaffirmed-rule example preserved its meaning but exposed a parser bug:
`This is one problem` became `00:01`. The fix belongs to the shared Python
parser: a weak `this is` prefix now needs a minute/second form or explicit
seconds unit. Explicit `this is at` cues remain supported. Regression tests cover
counts and real time expressions. This is the only change to the existing
production pipeline source; no provider, Swift contract or installed app changed.

## Reusable safeguards

- `projected_time_markers()` replaces only verified spoken-time spans for the
  model's writing input. Exact quotes and offsets remain in evidence. Replacing
  the markers with their stored quotes reconstructs the source exactly. The
  writer does not need to reinterpret numeric restarts. All other source words
  remain unchanged; ambiguous labels, approximations and ranges remain core-owned.
- `parse_body_contract()` checks exact location-key coverage, duplicate JSON
  keys, nonempty paragraphs and general-note structure. The existing renderer
  resolves known source IDs in prose and rejects unknown IDs, numeric times
  and leaked control tokens. No model-generated heading is trusted.
- `--text-only-tokens` masks unused special tokens during generation, while
  retaining termination and any requested thought-channel controls. Output
  checks remain necessary.
- `review_packet()` provides exact source passages for checking qualifications,
  revisions and independent scope, plus broad draft statements. It is a
  conservative literal-cue aid, not an error detector or acceptance classifier.
  Legitimate instructions can be included; an empty checklist never approves a
  draft. Nearby source sentences are context, not validated note assignments.

## Experiments retained for reproducibility

The local runner supports `--profile compact-v2`, `--body-contract`,
`--source-decisions`, `--text-only-tokens`, `--replace-time-spans`,
`--thinking-budget`, and `--max-attempts`. These flags are opt-in and do not
register an app provider. Body-contract instructions override the selected
Markdown profile; use the recorded instruction hash and snapshot to identify
the actual prompt. Source-decision prompts also have their own saved plans.

Forced thought closure is an experiment, not a reliable speed policy. It can
move unfinished reasoning into the answer channel. The Markdown experiment
rejects unexpected preambles and repeated channel boundaries; focused-note
experiments also check paragraph structure. These checks do not prove that
ordinary prose is free of reasoning or editorial errors.

`scripts/experiment-focused-notes.py` accepts `--focus T001 T004`, supplies the
whole transcript to each request, and caps each answer. The later variation
uses `--thinking-budget 512 --focus-id-only`. Focused requests were selected at
known development failure points and cannot establish general reliability.

All private runs pass `--skip-jev`, use offline loading and verify model hashes.
No private input or output went to a separate inference service or Jev. Full
traces, snapshots, failed attempts and replay reports are in the ignored
`build/diagnostics/gemma12-reliability-2026-11-04/` directory. The two new public
synthetic cases are in `tests/fixtures/gemma-reliability-controls.json`; the
existing Jev calibration questions/policy are unchanged.

## Next model experiment: approved examples and a small adapter

MLX provides LoRA/QLoRA tooling, but this exact 12B training configuration has
not been validated. Treat adapter training as a proposed experiment, not a
demonstrated improvement. Keep the original checkpoint immutable and measure
the adapter plus base-model payload against the 10 GB ceiling. The current
payload leaves 239,045,326 bytes of headroom. Do not assume an arbitrary adapter
or fused export will fit.

Before training, create source-approved pairs from additional real dictations:

1. Preserve the original transcript, its hash, verified timing evidence, and
   the approved notes. Record which original statements were later revised,
   which conditions govern an instruction, and which ideas are independent.
2. Include counterexamples: reaffirmed broad rules, genuine alternatives,
   unchanged instructions and resolved worries. Teaching only retractions would
   encourage overcorrection.
3. Split by recording, never by nearby notes from the same recording. Keep the
   existing known recording as a development regression case; it is not a blind
   test. Do not train on the evaluation controls while reporting their results
   as unseen performance.
4. Start with a minimal offline training/runtime compatibility check, then
   compare the adapter with the unchanged base on held-out recordings. Require
   correct scope, conditions, timing, completion and latency, not only lower
   training loss or fluent prose. Do not use self-judging as the acceptance gate.

Training and telemetry integrations must remain outside the app/CLI. Do not
upload private data or enable remote experiment trackers. No dataset was
uploaded or adapter created in this round.

References: [MLX adapter guide](https://github.com/ml-explore/mlx-lm/blob/main/mlx_lm/LORA.md),
[MLX generation interface](https://github.com/ml-explore/mlx-lm/blob/main/mlx_lm/generate.py),
[Gemma thought-channel documentation](https://ai.google.dev/gemma/docs/capabilities/thinking),
[reported forced-closure leakage](https://github.com/google-ai-edge/LiteRT-LM/issues/4008).

## Validation

All 251 Python tests pass. The standard `scripts/test.py --offline` entrypoint
still encounters the iCloud Swift build-path error; Swift tests pass using the
separate scratch directory. Original private source files are unchanged. These
checks establish development invariants, not native formatting acceptance or
release readiness.
