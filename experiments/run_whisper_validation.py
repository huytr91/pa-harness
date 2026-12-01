#!/usr/bin/env python3
"""run_whisper_validation.py — Does the harness rank real pipelines correctly?

Runs pa-harness with a REAL faster-whisper adapter on the VIVOS test
samples (samples-real/audio-transcription), tiny vs small, then scores the
stored run outputs against the human transcripts (ground_truth.json) with
word-level WER and compares:

  harness relative-quality ranking   vs.   ground-truth WER ranking

WER text normalization (applied to both sides): lowercase, strip
punctuation, collapse whitespace. Word-level Levenshtein / reference words.

Usage:  python experiments/run_whisper_validation.py
Requires: pip install faster-whisper (plus harness requirements)
Output: experiments/whisper-validation-results.json + printed summary
"""

from __future__ import annotations

import json
import os
import re
import string
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pa_adapters  # noqa: F401,E402 — registers builtin adapters
import whisper_real  # noqa: F401,E402 — registers the real whisper-faster adapter

from benchmark_engine import run_experiment  # noqa: E402
from pipeline_loader import load_pipeline, load_problem  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SAMPLES = os.path.join(ROOT, "samples-real", "audio-transcription")
DB = os.path.join(HERE, "whisper-validation.duckdb")
PIPELINES = [
    os.path.join(HERE, "asr-faster-whisper-tiny-v1.yaml"),
    os.path.join(HERE, "asr-faster-whisper-small-v1.yaml"),
]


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
    if os.path.exists(DB):
        os.remove(DB)
    problem = load_problem(os.path.join(ROOT, "problem.audio.example.yaml"))
    pipelines = [load_pipeline(p) for p in PIPELINES]
    report = run_experiment(
        pipelines=pipelines, problem=problem, samples_dir=SAMPLES,
        db_path=DB, runs_per_sample=3,
    )

    harness = {}
    for outcome in report.outcomes:
        if outcome.observation:
            o = outcome.observation
            harness[outcome.pipeline.pipeline_id] = {
                "quality_relative": round(o.quality, 4),
                "quality_confidence": o.quality_confidence,
                "latency_p50_ms": round(o.latency_p50, 1),
                "success_rate": o.success_rate,
            }

    gt = json.load(open(os.path.join(SAMPLES, "ground_truth.json"), encoding="utf-8"))
    import duckdb

    con = duckdb.connect(DB, read_only=True)
    rows = con.execute(
        "SELECT pipeline_id, sample_file, output_text FROM runs WHERE success"
    ).fetchall()
    con.close()

    per_pipeline: dict[str, list[float]] = {}
    per_sample: dict[str, dict[str, float]] = {}
    for pid, sample_file, output_text in rows:
        name = os.path.basename(sample_file)
        w = wer(normalize(gt[name]), normalize(output_text))
        per_pipeline.setdefault(pid, []).append(w)
        per_sample.setdefault(pid, {})[name] = round(w, 4)

    truth = {
        pid: round(sum(ws) / len(ws), 4) for pid, ws in per_pipeline.items()
    }

    harness_rank = sorted(harness, key=lambda p: -harness[p]["quality_relative"])
    truth_rank = sorted(truth, key=lambda p: truth[p])
    verdict = "MATCH" if harness_rank == truth_rank else "MISMATCH"

    result = {
        "experiment_id": report.experiment_id,
        "samples": len(gt),
        "harness": harness,
        "ground_truth_mean_wer": truth,
        "per_sample_wer": per_sample,
        "harness_ranking_best_first": harness_rank,
        "wer_ranking_best_first": truth_rank,
        "verdict": verdict,
    }
    out_path = os.path.join(HERE, "whisper-validation-results.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)

    print(json.dumps(result, ensure_ascii=False, indent=1))
    print(f"\nVERDICT: harness ranking {'matches' if verdict == 'MATCH' else 'does NOT match'} ground-truth WER ranking")


if __name__ == "__main__":
    main()
