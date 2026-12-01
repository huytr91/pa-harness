#!/usr/bin/env python3
"""fetch_samples.py — Download the public real-data sample pack for pa-harness.

Sources (all public, no accounts/keys):
  document-ocr        6 disclosure PDFs (BCTC / giải trình) of listed VN
                      companies, via CafeF's public CDN (cafef1.mediacdn.vn)
  audio-transcription 12 utterances from the VIVOS test split (Vietnamese
                      read speech + transcripts), via the Hugging Face
                      datasets-server rows API (mirror: ademax/vivos-vie-speech2text)
  image-classification 20 CIFAR-10 test images (first 2 per class, with
                      labels), via the Hugging Face datasets-server rows API
                      (uoft-cs/cifar10)

Sample binaries are written next to this script and are git-ignored
(see samples-real/.gitignore) — the repo publishes metrics only, matching
the SAMPLE beachhead policy. Ground-truth files ARE written as JSON:
  audio-transcription/ground_truth.json   {file: transcript}
  image-classification/ground_truth.json  {file: class label}

Usage:  python samples-real/fetch_samples.py
Requires: requests (pip install requests)
"""

from __future__ import annotations

import json
import os

import requests

BASE = os.path.dirname(os.path.abspath(__file__))
ROWS_API = "https://datasets-server.huggingface.co/rows"

PDFS = {
    "hd6-bctc-q2-2026-cong-ty-me.pdf": "https://cafef1.mediacdn.vn/download/030826/hd6-bao-cao-tai-chinh-quy-2-2026-cong-ty-me-1-628412.pdf",
    "dnh-bctc-q2-2026.pdf": "https://cafef1.mediacdn.vn/download/270726/dnh-bao-cao-tai-chinh-quy-2-2026-0-626788.pdf",
    "tfc-bctc-q2-2026.pdf": "https://cafef1.mediacdn.vn/download/030826/tfc-bao-cao-tai-chinh-quy-2-2026-2-628416.pdf",
    "dri-bctc-q2-2026.pdf": "https://cafef1.mediacdn.vn/download/310726/dri-bao-cao-tai-chinh-quy-2-2026-1-628015.pdf",
    "cmx-bctc-q2-2026.pdf": "https://cafef1.mediacdn.vn/download/030826/cmx123035-bao-cao-tai-chinh-quy-2-2026-1-628698.pdf",
    "mvc-bctc-hop-nhat-q1-2026.pdf": "https://cafef1.mediacdn.vn/download/060526/mvc-bao-cao-tai-chinh-hop-nhat-quy-1-0-613448.pdf",
}

CIFAR_LABELS = ["airplane", "automobile", "bird", "cat", "deer",
                "dog", "frog", "horse", "ship", "truck"]


def rows(session, dataset, config, split, offset, length):
    r = session.get(ROWS_API, params={"dataset": dataset, "config": config,
                                      "split": split, "offset": offset,
                                      "length": length}, timeout=60)
    r.raise_for_status()
    return r.json()["rows"]


def main() -> None:
    s = requests.Session()

    doc_dir = os.path.join(BASE, "document-ocr")
    os.makedirs(doc_dir, exist_ok=True)
    for name, url in PDFS.items():
        path = os.path.join(doc_dir, name)
        if not os.path.exists(path):
            path_tmp = path + ".part"
            with s.get(url, timeout=300, stream=True) as r:
                r.raise_for_status()
                with open(path_tmp, "wb") as f:
                    for chunk in r.iter_content(1 << 20):
                        f.write(chunk)
            os.replace(path_tmp, path)
        print("doc  ", name, os.path.getsize(path), "bytes")

    audio_dir = os.path.join(BASE, "audio-transcription")
    os.makedirs(audio_dir, exist_ok=True)
    gt = {}
    for i, row in enumerate(rows(s, "ademax/vivos-vie-speech2text",
                                 "default", "test", 0, 12), 1):
        name = f"vivos-test-{i:02d}.wav"
        data = s.get(row["row"]["audio"][0]["src"], timeout=120).content
        with open(os.path.join(audio_dir, name), "wb") as f:
            f.write(data)
        gt[name] = row["row"]["transcription"]
        print("audio", name, len(data), "bytes")
    with open(os.path.join(audio_dir, "ground_truth.json"), "w",
              encoding="utf-8") as f:
        json.dump(gt, f, ensure_ascii=False, indent=1)

    img_dir = os.path.join(BASE, "image-classification")
    os.makedirs(img_dir, exist_ok=True)
    gt, seen = {}, {c: 0 for c in CIFAR_LABELS}
    for row in rows(s, "uoft-cs/cifar10", "plain_text", "test", 0, 100):
        label = CIFAR_LABELS[row["row"]["label"]]
        if seen[label] >= 2:
            continue
        seen[label] += 1
        name = f"cifar10-test-{label}-{seen[label]:02d}.jpg"
        data = s.get(row["row"]["img"]["src"], timeout=120).content
        with open(os.path.join(img_dir, name), "wb") as f:
            f.write(data)
        gt[name] = label
        print("image", name, len(data), "bytes")
        if len(gt) >= 20:
            break
    with open(os.path.join(img_dir, "ground_truth.json"), "w",
              encoding="utf-8") as f:
        json.dump(gt, f, ensure_ascii=False, indent=1)

    print("Done. Sample counts: docs=6 audio=12 images=20")


if __name__ == "__main__":
    main()
