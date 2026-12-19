# Local formatters below 10 GB

This development comparison extends the [E4B experiment](GEMMA_GROUNDED_EXPERIMENT.md)
without changing the app, provider defaults or production formatting path.

The tested checkpoints were:

| Checkpoint | Downloaded payload | Pinned revision |
|---|---:|---|
| `mlx-community/gemma-4-12B-it-6bit` | 9,760,954,674 bytes | `2fe53aeb9b8686eefa543a60d6aa364c5b219aac` |
| `Qwen/Qwen3-14B-MLX-4bit` | 7,862,398,035 bytes | `ba63a5141812f9870287df53341123a71ba41433` |

Both fit the 10 GB file-size ceiling without repacking. The first-request
instructions and annotated transcript were verified identical to the completed
E4B run. Reasoning runs used seeds 42 and 43; each model also received one
non-reasoning check at seed 42. The same 20 private comparison criteria remained
fixed. Model-family sampling followed the respective upstream documentation.

Gemma 12B reasoning preserved more detail and uncertainty than E4B, but repeated
errors in reconciling later corrections and keeping independent topics separate.
Its runs took 268.3 and 162.1 seconds on an M1 Max with 64 GB memory; peak MLX
allocation was 10.90 GB. Non-reasoning was faster at 54.4 seconds but worse in
content and structure. Qwen 14B did not provide a reliable improvement. None of
the six outputs was semantically accepted. This is a known development case,
not a held-out or independent benchmark.

## Reproduction

Use the existing isolated Python 3.12.14 environment with MLX 0.32.4, MLX-LM
0.32.2 and Transformers 5.22.1. `scripts/experiment-local-notes.py` accepts a
local manifest containing `name`, `repo`, `revision`, `local_dir`, `bytes`, and
`files` entries with `name`, `bytes`, and `sha256`. It verifies model files before
loading, limits the payload to 10 decimal GB, uses offline model loading, and
refuses an existing output directory. It never downloads or invokes Jev.

```sh
/path/to/isolated/venv/bin/python scripts/experiment-local-notes.py \
  --model-manifest /path/to/local-model-manifest.json \
  --family gemma \
  --transcript /path/to/private-transcript.txt \
  --title 'Local review experiment' \
  --output-dir build/diagnostics/a-new-comparison \
  --seeds 42 43 --thinking --skip-jev
```

Use `--family qwen3` for the Qwen checkpoint. Omitting `--thinking` selects the
explicit non-reasoning experiment. A request has an 8,192-token default budget
and at most one structural repair. Raw candidates, complete traces, model/source
hashes, implementation snapshots, timings and MLX allocation measurements are
preserved per seed. Expected run failures produce a nonzero process exit status.

The core owns markers and rendered time labels. At the time of these runs its
label validator did not establish nonempty paragraphs, complete source coverage,
correct grouping or semantic fidelity. Later [Gemma tuning](GEMMA_12B_TUNING.md)
adds nonempty-paragraph and token checks, but coverage, grouping and fidelity
remain manual review findings in this prototype;
`draft_for_review` must never be treated as editorial acceptance. Failed variants
and raw T references remain in the private evidence rather than being silently
fixed or replaced.

Private sources, outputs and model weights remain outside version control. No
native or release acceptance is claimed. See the ignored local diagnostic report
under `build/diagnostics/local-model-10gb-2026-11-03/REPORT.md` for full evidence.
