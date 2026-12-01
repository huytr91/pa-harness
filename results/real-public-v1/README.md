# Real public data — first run (all 3 domains)

First benchmark run of pa-harness on **real, public input files** instead of
the simulated `.txt` placeholders in `samples/`. Data pack: `samples-real/`
(rebuild it with `python samples-real/fetch_samples.py` — sample binaries are
not committed, metrics only, same policy as the SAMPLE beachhead).

## Evidence level

Inputs are real; adapters in pa-adapters are still deterministic mocks.
Latency/RAM/success are measured for real on the contributor machine, and the
PDF pipelines extract the **real pypdf text layer**. Quality is relative
cross-pipeline agreement (Bradley-Terry), **not** ground-truth CER/WER/accuracy.
Ground truth ships with the pack (`ground_truth.json` for audio/images) so a
future real adapter can be scored absolutely.

**Hardware:** `x86_64` · 4 cores · RAM `<8GB` · GPU `none`
**Workload:** document-ocr 6 PDFs × 3 runs × 2 pipelines = 36 runs ·
audio 12 WAV × 3 × 2 = 72 runs · image 20 JPG × 3 × 2 = 120 runs

## Inputs

| Domain | Samples | Origin |
|--------|---------|--------|
| document-ocr | 6 PDFs, 1–15 pages, 0.19–15 MB | Public disclosure filings (BCTC Q1/Q2 2026 + explanations) of listed VN companies via CafeF CDN |
| audio-transcription | 12 WAV, 16 kHz, 60–214 KB | VIVOS test split (AILAB, VNU-HCM) — Vietnamese read speech with human transcripts |
| image-classification | 20 JPG, 32×32, 2 per class | CIFAR-10 test split (Krizhevsky, U. Toronto) |

## Observations (aggregated)

| domain | pipeline | p50 ms | p95 ms | RAM MB | success | quality* | runs |
|--------|----------|--------|--------|--------|---------|----------|------|
| document-ocr | `vn-pdf-extract-lite-v1` | 97.7 | 295.9 | 105.4 | 100% | 0.500 | 18 |
| document-ocr | `vn-pdf-extract-deep-v1` | 110.2 | 447.0 | 126.5 | 100% | 0.500 | 18 |
| audio-transcription | `audio-transcription-baseline-v1` | 442.5 | 917.7 | 52.5 | 100% | 0.502 | 36 |
| audio-transcription | `audio-transcription-diarized-v1` | 554.8 | 1159.4 | 57.8 | 100% | 0.498 | 36 |
| image-classification | `image-classification-baseline-v1` | 77.1 | 78.2 | 47.3 | 100% | 0.509 | 60 |
| image-classification | `image-classification-clip-v1` | 51.8 | 51.9 | 47.4 | 100% | 0.491 | 60 |

\*quality = relative cross-pipeline agreement, **not** CER/WER/accuracy.

## Reading the numbers

- **OCR:** lite and deep tie on relative quality for this set — all 6 PDFs
  carry a usable text layer, so the deep pipeline's extra step buys latency
  cost (+13% p50, +20% RAM) without agreement gain here. A set with scanned,
  text-less PDFs is where the two should separate; this pack has none yet.
- **Audio:** the diarized candidate is ~25% slower at p50 (extra step +
  higher simulated ASR noise) with no quality gain — the harness correctly
  prices the extra step. Absolute WER awaits a real ASR adapter; transcripts
  are in the pack for that day.
- **Image:** clip-only is ~33% faster than the ResNet+CLIP+ensemble baseline
  at near-equal relative quality — on 32×32 inputs the ensemble's extra steps
  show up purely as latency.

Full per-sample detail: [`results.json`](results.json).

## Reproduce

```bash
pip install requests
python samples-real/fetch_samples.py

python cli.py run --problem problem.ocr-sample.yaml \
  --pipelines pipelines/vn-pdf-extract-lite-v1.yaml pipelines/vn-pdf-extract-deep-v1.yaml \
  --samples-dir samples-real/document-ocr --db benchmarks-real-ocr.duckdb --runs 3

python cli.py run --problem problem.audio.example.yaml \
  --pipelines pipelines/audio-transcription-baseline-v1.yaml pipelines/audio-transcription-diarized-v1.yaml \
  --samples-dir samples-real/audio-transcription --db benchmarks-real-audio.duckdb --runs 3

python cli.py run --problem problem.image.example.yaml \
  --pipelines pipelines/image-classification-baseline-v1.yaml pipelines/image-classification-clip-v1.yaml \
  --samples-dir samples-real/image-classification --db benchmarks-real-image.duckdb --runs 3
```
