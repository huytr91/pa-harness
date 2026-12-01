# Whisper validation experiment — does the harness rank REAL pipelines correctly?

**Date:** 2026-12-01 · **Verdict: quality layer FAILED, measurement layer PASSED**

## Setup

- Real adapter: `whisper_real.py` registers `whisper-faster` (faster-whisper,
  CPU int8, model from step config, self_confidence = exp(mean avg_logprob)).
  WAV decoding done with stdlib `wave` (PyAV >= 15 removed the
  `metadata_errors` kwarg faster-whisper 1.2.1 relies on).
- Pipelines: `asr-faster-whisper-tiny-v1` vs `asr-faster-whisper-small-v1`
  (each: whisper-faster -> mock text-normalizer).
- Data: 12 VIVOS test utterances (`samples-real/audio-transcription`) with
  human transcripts as ground truth. 3 runs/sample, 72 runs total.
- Ground truth scoring: word-level WER, both sides normalized (lowercase,
  punctuation stripped). Script: `run_whisper_validation.py`;
  raw numbers: `whisper-validation-results.json`.

## Results

| pipeline | harness quality* | harness conf | latency p50 | **true mean WER** |
|----------|-----------------|--------------|-------------|-------------------|
| tiny     | 0.500           | 0.97         | 598 ms      | **0.427** |
| small    | 0.500           | 0.97         | 2,984 ms    | **0.190** |

\*relative Bradley-Terry quality. Small is really **2.25x better** on WER and
5.0x slower — the harness measured the latency gap exactly and the quality
gap **not at all** (exact tie, at 0.97 stated confidence).

## Diagnosis (all three causes are in the code, verified by reading)

1. **Self-confidence never enters the ranking.** `aggregate_quality_signals()`
   receives `self_confidence` but only stores it in the report; the pairwise
   outcome is built solely from the structural-validator gap and agreement.
   The one signal that separates real ASR models is plumbed in and unused.
2. **The structural validators measure the mock's own noise, not errors.**
   `_v_no_corruption_markers` counts `#` characters — the exact marker the
   mock ocr-engine injects to simulate noise (its docstring says so). Real
   Whisper errors are word substitutions: invisible to all 4 validators
   (non-empty, no `#`, no table, no invoice total) → both pipelines score
   1.0 everywhere → struct_gap = 0 → every pairwise outcome is a tie → BT
   returns exactly 0.5/0.5. In mock-world the ranking "worked" circularly.
3. **quality_confidence is taken from the LAST step.** The mock
   text-normalizer returns a hardcoded 0.97, overwriting the real model's
   confidence (tiny measured 0.367 on a test sentence) — hence both
   pipelines report confidence 0.97 despite the tie.

Side observation: sample vivos-test-05 (spoken numbers) — small scores WER
1.0 vs tiny 0.83 because small outputs digits ("26, 27") where the reference
spells words out. A normalization artifact, not a model regression.

## What this means

- Latency / RAM / success measurement: trustworthy with real adapters.
- Relative quality (the project's core claim — rank without ground truth):
  **not validated; currently ranks real ASR pipelines at chance**, because
  its discriminative signal was an artifact of the mock adapters.
- Fix directions: (a) feed the self-confidence gap into PairwiseOutcome;
  (b) take self-confidence from the domain step, not the last step;
  (c) add domain validators that respond to real errors (e.g. Vietnamese
  dictionary-word ratio for ASR); (d) when ground truth exists (the data
  pack ships it), report absolute WER/accuracy alongside relative quality.

## Post-fix re-validation (same day, fixes (a) + (b) applied)

- (a) `quality_signals.aggregate_quality_signals`: self-confidence gap now
  enters the pairwise outcome (`confidence_weight=0.5`).
- (b) `runner.run_once`: run self-confidence = FIRST non-None step
  confidence (the primary model's), not the last step's.
- (c) **Tested and REJECTED with evidence:** a syllable-lexicon ratio built
  from the OCR pack's BCTC PDFs (1,708 syllables, independent corpus)
  scored tiny 0.496 vs small 0.490 on the stored outputs — no separation;
  Whisper's wrong syllables are still common syllables, and a finance
  lexicon covers only ~half of everyday speech. Not shipped. A full
  Vietnamese dictionary or an LM-based validator remains future work.
- Re-run (72 runs, pytest 9/9 still green):

| pipeline | quality before | quality after | conf before | conf after | true WER |
|----------|---------------:|--------------:|------------:|-----------:|---------:|
| tiny     | 0.500 | 0.402 | 0.97 (fake) | 0.448 | 0.427 |
| small    | 0.500 | **0.599** | 0.97 (fake) | 0.706 | **0.190** |

**Ranking now MATCHES ground truth** (small > tiny), and the reported
confidence is honest — it is the model's own average confidence, so the
weaker model also reports lower confidence in itself.

Scope note: this validates the ranking for one real domain pair (ASR,
2 candidates, 12 samples). It does not prove the OCR/vision quality paths,
which still lean on the structural validators.
