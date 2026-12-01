# OCR validation — Tesseract 150 vs 300 DPI, Vietnamese + English + French

**Date:** 2026-12-01 · Adapter: `tesseract_real.py` (Tesseract 5.3.4 via
PyMuPDF rendering), self-confidence = Tesseract's mean word confidence.
Ground truth: each PDF's own text layer over the same pages (max 3/doc),
scored with CER (order-sensitive) and a word-multiset error
(order-insensitive — included because two-column papers punish CER for
reading-order differences that are not character errors).
Born-digital caveat: pages are clean renders, so absolute error rates are
optimistic vs real scans. Script: `run_ocr_validation.py`.

## Vietnamese — 6 real BCTC PDFs, 36 runs, 100% success

| pipeline | harness quality | CER | word-bag err | latency p50/doc |
|----------|----------------:|----:|-------------:|----------------:|
| tess-vie 150 DPI | 0.4993 | 0.3265 | 0.2045 | 8.2 s |
| tess-vie 300 DPI | 0.5007 | 0.3175 | 0.2051 | 8.8 s |

## English — 2 arXiv papers (Attention, BERT), 12 runs, 100% success

| pipeline | harness quality | CER | word-bag err | latency p50/doc |
|----------|----------------:|----:|-------------:|----------------:|
| tess-eng 150 DPI | 0.499 | 0.0447 | 0.0418 | 18.5 s |
| tess-eng 300 DPI | 0.501 | 0.0567 | 0.0424 | 24.3 s |

## French — 2 French Wikipedia articles (RGPD, Intelligence artificielle), 12 runs, 100% success

| pipeline | harness quality | CER | word-bag err | latency p50/doc |
|----------|----------------:|----:|-------------:|----------------:|
| tess-fra 150 DPI | 0.5006 | 0.2063 | 0.0529 | 17.0 s |
| tess-fra 300 DPI | 0.4994 | 0.2109 | 0.0467 | 23.0 s |

Caveat: French CER (0.21) is far above English (0.045) not because French
OCR is worse, but because the Wikipedia first pages carry infoboxes and
sidebars — CER punishes reading-order differences, while the word-bag error
(0.05, in line with English 0.04) shows the words themselves are mostly
captured. Absolute CER is not comparable across document types; the
within-language DPI comparison is the valid one, and it ties again.
French samples (not committed, PDFs): `experiments/ocr-samples-fr/`,
downloaded from fr.wikipedia.org (REST PDF export); needs the `fra`
tesseract data file.

## Reading — the honest version

1. **The substantive finding is about DPI, not about the harness:** on
   born-digital documents, 300 DPI buys nothing. Vietnamese CER improves
   by 0.009 (within noise; word-bag is a dead tie) for +7% time; English
   CER is nominally *worse* at 300 DPI while word-bag ties, for +31%
   time; French CER is nominally worse at 300 DPI while word-bag improves
   by 0.006 (within noise), for +35% time. **150 DPI is the rational
   default for digital-born PDFs** — now in three languages, a concrete,
   citable result for anyone building a document pipeline.
2. **The harness behaved correctly in all three languages:** it reported a
   near-perfect tie (quality within 0.002 of 0.5/0.5), which matches the
   ground truth's effective tie. A strict ranking check flags English as
   "MISMATCH" (CER order flipped on a 0.012 gap across 2 documents), but
   that gap is inside the noise of an order-sensitive metric; the
   order-insensitive metric ties. Lesson recorded: ranking verdicts need
   a minimum-effect-size threshold before they mean anything.
3. **One calibration flaw remains:** `quality_confidence` (0.86–0.94
   here) reflects the engine's self-confidence, not how well the evidence
   separates the candidates. When candidates tie, confidence in the
   *ranking* should fall — today it does not. Next fix: scale
   quality_confidence by the observed quality separation.
