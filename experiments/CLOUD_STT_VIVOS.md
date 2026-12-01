# Cloud STT vs local Whisper on VIVOS — is the hybrid thesis real?

**Date:** 2026-12-01 · Same 12 VIVOS clips, same WER scoring as the local
validation (`WHISPER_VALIDATION.md`). Cloud side: Gemini 3.5 Flash via the
generateContent API (general LLM used as a transcriber), free-tier key,
called from this VM. Local side: faster-whisper on this VM's CPU.
Script: `run_cloud_stt_vivos.py`; raw: `cloud-stt-vivos-results.json`.

| system | mean WER | latency p50 | latency behaviour | marginal cost | audio leaves machine |
|--------|---------:|------------:|-------------------|--------------:|:--------------------:|
| local tiny | 0.427 | 0.6 s | stable | ~0 | no |
| local small | 0.190 | 3.0 s | stable | ~0 | no |
| cloud Gemini 3.5 Flash | **0.017** | 16.4 s | 1.7 s on first calls, degrading to 10–28 s; 2 timeouts in 13 calls | ~1.3k tokens total (≈ free tier) | **yes** |

Per-sample: Gemini scored WER 0.000 on 11 of 12 clips (only vivos-test-12
at 0.200). It also solved the spoken-numbers clip (test-05) that defeated
both local models, spelling numbers out as the reference does.

## Reading

- **Quality: cloud wins by an order of magnitude** (0.017 vs 0.190). A
  frontier LLM transcribing Vietnamese is simply in another class than a
  0.5B local model. Caveat: Gemini is not a dedicated STT endpoint — a
  hosted Whisper-large would likely also beat local small on WER with far
  better latency; the axis that matters is cloud tier vs local tier.
- **Latency/reliability: local wins here.** Cloud p50 was inflated by
  free-tier throttling and the model's reasoning tokens; the first calls
  took ~2 s. Either way it is variable and network-bound (2 timeouts),
  while local latency is boring and predictable.
- **Privacy: local is the only option** when audio may not leave the
  premises (the finance-client case). No quality gap changes that.

**Conclusion:** no single winner — the best choice flips with the user's
constraints (quality vs latency vs privacy vs cost). That is precisely the
condition under which a measured fit-scoring layer earns its keep, and it
supports extending pa-harness from hardware-fit to constraint-fit
(budget / latency / language / privacy), benchmarking mixed local+cloud
pipelines with one ruler.
