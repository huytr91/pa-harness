# Validated benchmark results

Every number on this page comes from a **real** adapter (no mocks), was
scored against **human ground truth**, and can be reproduced from the
scripts in [`experiments/`](../../experiments). Mock-adapter results live
in [`results/real-public-v1/`](../real-public-v1) and are labelled as such.

Reference machine for all runs below: cloud VM, x86_64, 4 cores, <8 GB
RAM, no GPU (2026-12-01). Your numbers will differ — that is the point of
the harness. [Run it on your machine and contribute yours.](../../) See
issue #5.

## Speech-to-text: local Whisper vs cloud LLM (Vietnamese, VIVOS test set)

12 utterances, human transcripts as ground truth, word-level WER.

| system | mean WER | latency p50 | notes |
|--------|---------:|------------:|-------|
| faster-whisper **tiny**, local CPU | 0.427 | 0.6 s | stable latency, audio never leaves the machine |
| faster-whisper **small**, local CPU | 0.190 | 3.1 s | stable latency, audio never leaves the machine |
| Gemini 3.5 Flash, cloud API | **0.017** | variable (~2 s first calls, up to 28 s on free tier) | 11/12 transcripts perfect; audio leaves the machine |

Takeaway: cloud wins raw quality by ~11x over the best local model here;
local wins latency predictability and privacy. The right choice depends
on your constraints — which is what the harness's fit scoring is for.
Method and caveats: `experiments/CLOUD_STT_VIVOS.md`,
`experiments/WHISPER_VALIDATION.md`.

The harness's own relative-quality ranking (no ground truth used) agrees
with the WER ranking for the two local pipelines: small 0.599 > tiny 0.402.

## OCR: Tesseract 150 vs 300 DPI, Vietnamese + English + French (CER vs PDF text layer)

Vietnamese: 6 real financial-report PDFs. English: 2 arXiv papers
(Attention Is All You Need; BERT). French: 2 French Wikipedia articles
(RGPD; Intelligence artificielle). Error scored two ways — CER
(order-sensitive) and a word-multiset error (order-insensitive).

| language / config | CER | word-bag err | latency p50/doc |
|---|---:|---:|---:|
| Vietnamese, 150 DPI | 0.327 | 0.205 | 8.2 s |
| Vietnamese, 300 DPI | 0.318 | 0.205 | 8.8 s |
| English, 150 DPI | **0.045** | 0.042 | 18.5 s |
| English, 300 DPI | 0.057 | 0.042 | 24.3 s |
| French, 150 DPI | 0.206 | 0.053 | 17.0 s |
| French, 300 DPI | 0.211 | 0.047 | 23.0 s |

Takeaway: **on born-digital PDFs, 300 DPI buys nothing** — quality is a
tie in all three languages (the harness's relative quality agrees: 0.499 vs
0.501), while 300 DPI costs +7% (Vietnamese) to +35% (French) more time.
150 DPI is the rational default for digital-born documents. French CER is
higher in absolute terms because Wikipedia first pages carry infoboxes and
sidebars that CER punishes for reading order — the word-bag error (0.05)
shows the words are mostly captured. Details and
caveats: `experiments/OCR_VALIDATION.md`.

## How to reproduce

```bash
pip install faster-whisper pymupdf pytesseract rapidfuzz   # + tesseract binary for OCR
python samples-real/fetch_samples.py
python experiments/run_whisper_validation.py
python experiments/run_cloud_stt_vivos.py   # needs GEMINI_API_KEY
python experiments/run_ocr_validation.py
```
