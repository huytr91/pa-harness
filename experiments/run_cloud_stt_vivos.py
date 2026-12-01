#!/usr/bin/env python3
"""run_cloud_stt_vivos.py — Cloud STT (Gemini) vs local Whisper on VIVOS.

Sends the same 12 VIVOS test clips used in the local validation to the
Gemini API for transcription, then scores WER against the same human
transcripts with the same normalization, so the numbers are directly
comparable with experiments/whisper-validation-results.json.

API key comes from the GEMINI_API_KEY environment variable only.
Usage: GEMINI_API_KEY=... python experiments/run_cloud_stt_vivos.py [model]
Default model: gemini-3.5-flash.
"""

from __future__ import annotations

import base64
import json
import os
import re
import string
import sys
import time

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SAMPLES = os.path.join(ROOT, "samples-real", "audio-transcription")
MODEL = sys.argv[1] if len(sys.argv) > 1 else "gemini-3.5-flash"
URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
PROMPT = (
    "Transcribe this Vietnamese audio verbatim. "
    "Output only the transcript text, nothing else."
)


def normalize(text: str) -> list[str]:
    text = text.lower().translate(str.maketrans("", "", string.punctuation))
    return re.sub(r"\s+", " ", text).strip().split()


def wer(ref: list[str], hyp: list[str]) -> float:
    if not ref:
        return 0.0 if not hyp else 1.0
    d = [[0] * (len(hyp) + 1) for _ in range(len(ref) + 1)]
    for i in range(len(ref) + 1):
        d[i][0] = i
    for j in range(len(hyp) + 1):
        d[0][j] = j
    for i in range(1, len(ref) + 1):
        for j in range(1, len(hyp) + 1):
            cost = 0 if ref[i - 1] == hyp[j - 1] else 1
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + cost)
    return d[len(ref)][len(hyp)] / len(ref)


def main() -> None:
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        sys.exit("GEMINI_API_KEY env var required")
    gt = json.load(open(os.path.join(SAMPLES, "ground_truth.json"), encoding="utf-8"))

    per_sample, latencies, tokens_in, tokens_out = {}, [], 0, 0
    out = os.path.join(HERE, "cloud-stt-vivos-results.json")
    if os.path.exists(out):  # resume: keep samples already transcribed
        prev = json.load(open(out, encoding="utf-8"))
        if prev.get("model") == MODEL:
            per_sample = {k: v for k, v in prev.get("per_sample", {}).items()
                          if "wer" in v}
            print(f"resuming: {len(per_sample)} samples already done")
    for name in sorted(gt):
        if name in per_sample:
            continue
        with open(os.path.join(SAMPLES, name), "rb") as f:
            b64 = base64.b64encode(f.read()).decode()
        body = {
            "contents": [{
                "parts": [
                    {"text": PROMPT},
                    {"inline_data": {"mime_type": "audio/wav", "data": b64}},
                ]
            }],
            "generationConfig": {"temperature": 0},
        }
        data, latency_ms, last_err = None, 0.0, None
        for attempt in range(3):  # cloud calls occasionally hang — retry
            t0 = time.perf_counter()
            try:
                resp = requests.post(
                    URL, json=body, headers={"x-goog-api-key": key}, timeout=90
                )
                latency_ms = (time.perf_counter() - t0) * 1000.0
                resp.raise_for_status()
                data = resp.json()
                break
            except Exception as e:  # timeout / 5xx / connection reset
                last_err = e
                print(f"{name}: attempt {attempt + 1} failed: {type(e).__name__}")
        if data is None:
            per_sample[name] = {"error": str(last_err)}
            continue
        text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
        usage = data.get("usageMetadata", {})
        tokens_in += usage.get("promptTokenCount", 0)
        tokens_out += usage.get("candidatesTokenCount", 0)
        w = wer(normalize(gt[name]), normalize(text))
        per_sample[name] = {"wer": round(w, 4), "latency_ms": round(latency_ms, 1),
                            "transcript": text}
        with open(out, "w", encoding="utf-8") as f:  # save progress per sample
            json.dump({"provider": "google-gemini", "model": MODEL,
                       "per_sample": per_sample}, f, ensure_ascii=False, indent=1)
        print(f"{name}: WER {w:.3f}  {latency_ms:.0f}ms  -> {text}")

    done = {k: v for k, v in per_sample.items() if "wer" in v}
    latencies = sorted(v["latency_ms"] for v in done.values())
    result = {
        "provider": "google-gemini",
        "model": MODEL,
        "samples": len(done),
        "mean_wer": round(sum(v["wer"] for v in done.values()) / len(done), 4),
        "latency_p50_ms": round(latencies[len(latencies) // 2], 1),
        "latency_mean_ms": round(sum(latencies) / len(latencies), 1),
        "total_prompt_tokens": tokens_in,
        "total_output_tokens": tokens_out,
        "per_sample": per_sample,
    }
    out = os.path.join(HERE, "cloud-stt-vivos-results.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in result.items() if k != "per_sample"},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
