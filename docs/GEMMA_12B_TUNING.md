# Gemma 12B fidelity experiments

This is development research, not an application provider. The app still uses
its existing providers and defaults. Private transcripts stay local and are
never passed to Jev. Continue to use `--skip-jev` for these private runs.

## Observed outcome

The first 6-bit intent-first draft completed in 131.9 seconds and improved topic
separation, but still lost qualifications and retained a superseded directive.
Its repeat hit the 8,192-token budget after 464.2 seconds. Neither 4-bit run
finished within that budget (349.7 and 349.8 seconds). The verified 6-bit payload
is 9,760,954,674 bytes; 4-bit is 6,773,372,848 bytes.

Both review modes failed validation and did not resolve the content problem.
Reasoning review cost 773.9 additional seconds; direct review cost 98.4. These
do not justify promoting the prompt or review stages into the app. The two
separate synthetic controls passed all 13 manual meaning checks, demonstrating
why small, explicit synthetic examples are insufficient for acceptance on real
dictation. All 229 Python tests and the Swift tests with a separate scratch path
passed; the standard offline wrapper still encountered its iCloud build-path
failure. No native or release acceptance is claimed.

## Prompt experiment

The `intent-first-v1` prompt in `cutnotes_core/experimental_profiles.py` asks the
model to reconcile later qualifications, separate independent topics, and retain
conditions and praise. Its examples are synthetic and are not the private
reference summary. The private reference and review criteria are never model
inputs. The original baseline profile remains available for comparison.

```sh
/path/to/isolated/venv/bin/python scripts/experiment-local-notes.py \
  --model-manifest /path/to/verified-model-manifest.json \
  --family gemma --transcript /path/to/private-transcript.txt \
  --title 'Local review experiment' \
  --output-dir build/diagnostics/a-new-gemma-experiment \
  --profile intent-first-v1 --thinking --seeds 42 43 --skip-jev
```

Use the pinned, isolated runtime described in
[the previous comparison](LOCAL_MODEL_10GB_EXPERIMENT.md). The runner checks all
model file hashes before loading and uses offline loading. Each output directory
must be new. Requests, raw outputs, implementation snapshots, sampling settings,
source/model hashes, processing times, and MLX allocation are saved.

## Optional amendment experiment

`--audit --audit-mode direct` asks Gemma for a second, non-reasoning pass that
returns JSON edits and missing general notes. `--audit-mode reasoning` enables
reasoning for that pass. Draft reasoning remains independently controlled by
`--thinking`. Each request allows at most one repair and is bounded by
`--max-tokens` (default 8,192).

Each amendment must quote a literal substring of the complete source. Core
validation checks the quote, paragraph ID, and replacement structure before
applying it. These are provenance and structure checks: a real quotation can
still be used to justify an incorrect interpretation. A successful audit is
**not** a semantic acceptance gate. The original draft is always retained;
failed audits produce a failed run rather than silently publishing the draft.

`--draft-run /path/to/prior/seed-42` reuses a successful draft on the identical
source for a single-seed audit experiment. Its report records the prior model,
draft hash and draft processing time. Add that time to the review time when
comparing end-to-end latency.

## Timestamp handling and evaluation

The experimental core supplies time labels, preserves ambiguous/approximate
times and ranges, rejects empty timed paragraphs and leaked control tokens, and
resolves valid internal time references in prose. It does not infer timestamps
for untimed ideas or establish that a paragraph belongs at its assigned time.

Keep the existing private comparison criteria fixed. The two separate synthetic
controls in `tests/fixtures/experimental-gemma-meaning.json` were frozen before
the first intent-first run. They exercise narrowing versus reaffirming a broad
rule, independent ideas versus real alternatives, uncertainty, praise, and
negative instructions. They are a small development check, not a representative
benchmark or a replacement for native acceptance. Do not pass their criteria
to the model, and do not tune against their results while calling them held out.

`draft_for_review`, valid quotes and passing unit tests never establish editorial
acceptance. The ignored experiment report under
`build/diagnostics/gemma12-tuning-2026-11-03/` records actual content review and
timings. Model weights and private evidence remain outside version control.
