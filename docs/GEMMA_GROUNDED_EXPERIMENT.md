# Gemma E4B grounded-note experiment

This is an opt-in development experiment, not a registered formatter provider or
release candidate. It leaves the Apple default, CLI machine contracts, Swift
client, transcription and existing formatter unchanged. Private inputs and
outputs stay local. Jev is not called.

## Text-only model package

The tested checkpoint is `mlx-community/gemma-4-e4b-it-4bit`, revision
`475b9088d29754a3379866cf5aeb6b41acd313c2`. Its full multimodal package exceeds
5 GB. The local text-only package is **4,231,414,640 bytes (4.231 decimal GB)**,
including tokenizer, configuration and a provenance manifest. This size is an
observed artifact size, not a general model-size estimate.

All 1,355 language tensors were retained byte-for-byte and individually hashed.
No further quantization was applied. Audio and vision tensors are omitted. The
installed MLX-LM `gemma4` text wrapper already discards those tensors when loading
the full checkpoint. This reduces storage size; it does not imply a 5 GB total
RAM requirement or support direct audio input.

`scripts/prepare-gemma-text-model.py` reproduces the packaging procedure from an
already downloaded single-file checkpoint, verifies retained tensor bytes,
enforces a 5,000,000,000-byte package limit, and refuses an existing destination.
Its generated manifest/README differs slightly from the first measured package,
so inspect its returned byte count instead of assuming an identical file hash.
Model weights and private examples must remain outside version control.

```sh
python3 scripts/prepare-gemma-text-model.py \
  --source /path/to/local/gemma4-e4b \
  --output /path/to/new/gemma4-e4b-text \
  --revision 475b9088d29754a3379866cf5aeb6b41acd313c2
```

## Grounding experiment

`cutnotes_core/grounded_notes.py` owns literal source spans, candidate cut-time
normalization, bounded response parsers, source coverage checks and rendering.
It does not broaden the production timestamp parser. Ambiguous spoken restarts
retain alternatives and show a timing-review footnote. Approximate times and
ranges remain explicit. The model selects source IDs and edits prose; it cannot
supply rendered timestamp values.

The simplest completed variant inserts time markers into the otherwise verbatim
transcript and asks for Markdown. The core validates the marker inventory and
replaces headings with source-owned time labels. Generated title text is omitted
because it can contain misleading raw numbers; the untouched candidate remains
in the diagnostics. There is no claim-level citation-coverage measurement in this
variant. One bounded structural repair is allowed; failures remain failures.

The explicit `--per-note` and `--whole-document` JSON modes are research variants
that showed grouping or structural failures on the development case. Source-ID
coverage and valid schemas did not establish semantic fidelity. Their traces and
implementation snapshots remain available in ignored local diagnostics.

The completed Markdown run took 35.9 seconds of inference and used 5.03 GB of
peak MLX allocation on an M1 Max with 64 GB memory. It still changed relationships
between notes and lost qualifications. **It is not accepted as equivalent to the
preferred reference, and no app integration is recommended from this case.**

The tested isolated runtime uses Python 3.12.14, MLX 0.32.4, MLX-LM 0.32.2 and
Transformers 5.22.1. These are research dependencies, not app dependencies.

```sh
/path/to/isolated/venv/bin/python scripts/experiment-gemma-grounded.py \
  --model-dir /path/to/local/gemma4-e4b-text \
  --transcript /path/to/transcript.txt \
  --title 'Review experiment' \
  --output-dir build/diagnostics/a-new-private-run \
  --marked-markdown --thinking --temperature 1.0 --skip-jev
```

Every run uses a new output directory and records implementation snapshots,
source/model hashes, complete request/response traces, timings, MLX allocation
statistics, source selections and structural results. Hugging Face/Transformers
offline flags are set and remote model code is disabled. No reference summary is
an input. Private artifacts must not be uploaded for evaluation.

The final run used temperature 1.0, top-p 0.95 and top-k 64 with seed 42, following
the [upstream Gemma model card's sampling settings](https://huggingface.co/google/gemma-4-E4B-it).
Earlier structured experiments used temperature 0.2. These are exploratory
variants, not a controlled ablation attributing every change to one setting.

## Validation limits

Synthetic unit tests exercise evidence preservation, timing ambiguity and
negative controls, source-ID contracts, rendering, byte-preserving packaging,
size limits and preservation of existing packages. Run
`python3 scripts/test.py --offline` for the Python/Swift subset.

The private development comparison must still be read against the actual
transcript and the user's preferred reference. A structurally valid draft is not
accepted editorial output. This case has been used to adjust the experimental
pipeline, so it is not a held-out benchmark. Integration would require separate
representative recordings, stability/performance checks and the usual native
and release gates.
