#!/usr/bin/env python3
"""run_ocr_validation.py — Does the harness rank REAL OCR pipelines correctly,
in three languages?

Pipelines: Tesseract at 150 DPI vs 300 DPI (the classic speed/quality
trade-off), run through pa-harness on:
  - Vietnamese: 6 real BCTC PDFs (samples-real/document-ocr)
  - English:    2 arXiv papers (experiments/ocr-samples-en)
  - French:     2 French Wikipedia articles (experiments/ocr-samples-fr)
Ground truth: each PDF's own text layer (same pages the OCR saw),
scored with CER (character error rate) + a word-multiset error that is
insensitive to reading-order differences (two-column papers).
Born-digital caveat: pages are clean renders, so absolute CER is
optimistic vs real scans — the RANKING comparison is what is tested.

Usage: python experiments/run_ocr_validation.py
Requires: tesseract binary (vie+eng), pip install pymupdf pytesseract rapidfuzz
English samples (not committed, PDFs): download into experiments/ocr-samples-en/
  https://arxiv.org/pdf/1706.03762  (arxiv-attention-1706.03762.pdf)
  https://arxiv.org/pdf/1810.04805  (arxiv-bert-1810.04805.pdf)
French samples (not committed, PDFs): download into experiments/ocr-samples-fr/
  https://fr.wikipedia.org/api/rest_v1/page/pdf/R%C3%A8glement_g%C3%A9n%C3%A9ral_sur_la_protection_des_donn%C3%A9es  (rgpd-fr-wikipedia.pdf)
  https://fr.wikipedia.org/api/rest_v1/page/pdf/Intelligence_artificielle  (ia-fr-wikipedia.pdf)
  Requires tesseract fra data (tessdata_fast fra.traineddata).
Vietnamese samples: symlink or copy samples-real/document-ocr/*.pdf into
experiments/ocr-samples-vi/ (after checking out the data pack).
"""

from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pa_adapters  # noqa: F401,E402
import tesseract_real  # noqa: F401,E402
import pymupdf
from rapidfuzz.distance import Levenshtein

from benchmark_engine import run_experiment  # noqa: E402
from pipeline_loader import load_pipeline, load_problem  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MAX_PAGES = 3

CASES = [
    {
        "lang": "vi",
        "problem": os.path.join(ROOT, "problem.example.yaml"),
        "samples": os.path.join(HERE, "ocr-samples-vi"),
        "pipelines": ["ocr-tess-vi-150.yaml", "ocr-tess-vi-300.yaml"],
    },
    {
        "lang": "en",
        "problem": os.path.join(HERE, "problem.ocr-en.yaml"),
        "samples": os.path.join(HERE, "ocr-samples-en"),
        "pipelines": ["ocr-tess-en-150.yaml", "ocr-tess-en-300.yaml"],
    },
    {
        "lang": "fr",
        "problem": os.path.join(HERE, "problem.ocr-fr.yaml"),
        "samples": os.path.join(HERE, "ocr-samples-fr"),
        "pipelines": ["ocr-tess-fr-150.yaml", "ocr-tess-fr-300.yaml"],
    },
]


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


def cer(ref: str, hyp: str) -> float:
    if not ref:
        return 0.0 if not hyp else 1.0
    return Levenshtein.distance(ref, hyp) / len(ref)


def word_bag_error(ref: str, hyp: str) -> float:
    r, h = Counter(ref.split()), Counter(hyp.split())
    if sum(r.values()) == 0:
        return 0.0 if sum(h.values()) == 0 else 1.0
    return sum((r - h).values()) / sum(r.values())


def reference_text(pdf_path: str) -> str:
    doc = pymupdf.open(pdf_path)
    text = "\n".join(page.get_text() for page in list(doc)[:MAX_PAGES])
    doc.close()
    return text


def main() -> None:
    import duckdb

    all_results = {}
    for case in CASES:
        lang = case["lang"]
        db = os.path.join(HERE, f"ocr-validation-{lang}.duckdb")
        if os.path.exists(db):
            os.remove(db)
        problem = load_problem(case["problem"])
        pipelines = [load_pipeline(os.path.join(HERE, p)) for p in case["pipelines"]]
        report = run_experiment(
            pipelines=pipelines, problem=problem, samples_dir=case["samples"],
            db_path=db, runs_per_sample=3,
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
        con = duckdb.connect(db, read_only=True)
        rows = con.execute(
            "SELECT pipeline_id, sample_file, output_text FROM runs "
            "WHERE success AND run_index = 0"
        ).fetchall()
        con.close()

        per_pipeline: dict[str, dict[str, list[float]]] = {}
        for pid, sample_file, output_text in rows:
            ref = norm(reference_text(sample_file))
            hyp = norm(output_text)
            m = per_pipeline.setdefault(pid, {"cer": [], "word_bag_error": []})
            m["cer"].append(cer(ref, hyp))
            m["word_bag_error"].append(word_bag_error(ref, hyp))
        truth = {
            pid: {
                "mean_cer": round(sum(m["cer"]) / len(m["cer"]), 4),
                "mean_word_bag_error": round(
                    sum(m["word_bag_error"]) / len(m["word_bag_error"]), 4
                ),
            }
            for pid, m in per_pipeline.items()
        }
        harness_rank = sorted(harness, key=lambda p: -harness[p]["quality_relative"])
        cer_rank = sorted(truth, key=lambda p: truth[p]["mean_cer"])
        all_results[lang] = {
            "samples": len(rows) // max(1, len(pipelines)),
            "harness": harness,
            "ground_truth": truth,
            "harness_ranking_best_first": harness_rank,
            "cer_ranking_best_first": cer_rank,
            "verdict": "MATCH" if harness_rank == cer_rank else "MISMATCH",
        }
        print(f"[{lang}] verdict: {all_results[lang]['verdict']}")

    out = os.path.join(HERE, "ocr-validation-results.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(all_results, f, ensure_ascii=False, indent=1)
    print(json.dumps(all_results, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
