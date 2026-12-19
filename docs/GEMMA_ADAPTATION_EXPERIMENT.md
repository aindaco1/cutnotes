# Gemma 12B adaptation experiment — November 4, 2026

Retain the unchanged 9,760,954,674-byte Gemma 4 12B 6-bit checkpoint as a research
candidate. This round did not establish an autonomous formatter that preserves
meaning as reliably as the supplied Astra reference. No experimental provider
was registered and app defaults remain unchanged.

## What actually ran

Sixteen full generations on the private benchmark, ten individual-note probes, four synthetic transfer
generations, a two-step adapter compatibility probe, and two complete adapter
training runs finished. All generation and training was local. Every benchmark input
used the original transcript; neither the Astra summary nor the review-criterion
answers appeared in prompts or training data. The original seven source/reference
artifacts still match their saved hashes.

The training targets were authored by Codex from synthetic dictations. They are
not approved real recordings. Training deliberately included narrowed objections,
reaffirmed broad rules, real alternatives, optional pickups, resolved worries,
uncertainty, and praise. The benchmark remains a repeatedly inspected development case;
the synthetic controls are not a substitute for independent real recordings.

## Findings

| Experiment | Result |
|---|---|
| Two or four short full-input/output examples | Valid complete output in both repeats; broad transition instruction remains. |
| Four examples with unrestricted reasoning, 6,144-token maximum | First run exhausts the limit; second retains broad rule and reverses synchronized blinking. |
| General notes first, then timed notes in reverse order | Both repeats separate smoke from the timed image; both retain the broad transition instruction. The renderer restores chronology. |
| Small synthetic adapter, 48 steps | Validation loss improves, but one benchmark run omits four timed keys and the other still distorts relationships. |
| Length-matched synthetic adapter, 64 steps | Does not fix transfer; invents a low-frame-rate remedy, misplaces final notes, and one repeat loses time keys. |
| Keyword-selected source excerpts, two focused examples | Eight of ten paragraphs pass structure; semantic failures include turning poster praise into criticism and introducing uncertainty about a successful crossfade. |
| Four examples, 4,096-token reasoning cap, forced JSON opening | One complete draft removes the global crossfade rule and separates the skull idea, but drops important caveats. Repeat retains the rule and requests more synchronized blinking. |
| Two length-matched examples without training | Both retain the broad transition rule and attach smoke to the timed image. |

The source-owned timestamp checks continue to reject unknown/missing IDs,
invented numeric times, malformed output and model control tokens. These gates
do not certify note meaning. In particular, source-valid headings can still
contain the wrong feedback.

The fixed 20-point manual comparison shows a tradeoff. The previous detailed
draft preserves 15 criteria, partially preserves four and fails the crossfade
revision. The new scope-improved draft preserves 11 and partially preserves nine:
it removes that consequential broad instruction but loses the opening music
caveat, the footage-availability condition and other qualifications/details.
These counts describe checklist granularity; they are not accuracy percentages.
Neither draft is accepted as an autonomous formatter.

## Transfer checks

The general-first/reverse drafting variant, with four short demonstrations, was
run on four source-only controls. The two shorter controls preserve all six
criteria each, including the distinction between narrowing and reaffirming a
rule. The fresh longer controls reproduce the real-recording failure pattern:
one links an independent pickup to a timed problem and attaches untimed praise to
an image; the other retains a superseded broad sound instruction and puts several
untimed subjects under the final time. Fluent output on short examples is not
evidence of reliability on longer dictation.

## Adapter implementation and outcome

`scripts/experiment-local-adapter.py` trains only LoRA leaves in the final eight
layers: rank 8, scale 8, query/output attention projections and the three MLP
projections. Original quantized weights remain frozen. The first training run
used 16 synthetic examples plus four validation examples, 48 steps and a 5e-5
learning rate. The second used 20 unique examples, with four longer examples
sampled twice (24 training rows), the same validation set, 64 steps and 2e-5.

The tokenized target uses the exact nonthinking generation prefix. The shipped
Gemma chat template inserts an empty thought channel when requesting generation
but not when rendering a complete assistant message. Merely masking the length
of the former in the latter would skip initial target tokens. The research runner
constructs prefix + answer + EOS explicitly and rejects truncation; actual
tokenizer round trips and unit tests check the boundary.

Both inference adapter packages measured 19,343,181 bytes, for a combined base
plus adapter payload of 9,780,297,855 bytes. Training took approximately 220 and
412 seconds; peak MLX memory was about 12.9 and 16.5 decimal GB. Disk payload and
working memory are different limits. Lower synthetic validation loss did not
predict fidelity on the benchmark.

All rejected adapter weight files were removed under the user's unused-model
cleanup authorization: 251,457,856 bytes across 13 files, including smoke-test,
checkpoint and export copies. Data, source, configuration, metrics, output,
hashes and removal manifests remain. Only the original 6-bit research model is
retained. No research model weights were written into the repository.

## Reproducibility and limitations

New runner flags include `--examples`, `--body-order general-first-reverse`,
`--temperature`, and `--adapter-path`. Body-contract reasoning can use
`--thinking-budget`; it records whether closure was forced and whether an opening
JSON brace was forced. This constrains syntax, not semantic fidelity. The
focused-note runner's optional `--topical-excerpts` uses literal keyword overlap
plus four neighboring source sentences, with verified times projected to IDs.
It records selected source IDs and does not claim completeness or correct scope.

Full traces, exact messages, snapshots, failed attempts, training data/preparation
scripts, controls and evaluations are in the ignored directory
`build/diagnostics/gemma12-adaptation-2026-11-04/`. The comparison report,
`COMPARISON.md`, is stored with the private evaluation materials.
Candidate Markdown files are copied unchanged; no reference-guided editorial
repairs were passed off as model output.

All 257 Python tests pass. The standard offline wrapper still fails at the
iCloud Swift build path; Swift tests pass using
`--scratch-path /tmp/cutnotes-gemma-grounded-swift-20261103`. Jev/native acceptance
and release gates were not run for these private local experiments. No private
source was uploaded to a separate inference or judging service.

Practical conclusion: keep the timestamp and structural safeguards, and require
source review for local drafts. More prompt variants or a tiny synthetic adapter
have not established reliable editorial acceptance. Further adaptation would
need a diverse set of approved real dictations and a separate recording-level
evaluation set; training on this reference and then scoring the same benchmark would not
demonstrate improvement.

Public implementation references: [MLX adapter guide](https://github.com/ml-explore/mlx-lm/blob/main/mlx_lm/LORA.md),
[Gemma 4 12B model card](https://huggingface.co/google/gemma-4-12B-it).
