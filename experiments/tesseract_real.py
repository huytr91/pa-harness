"""tesseract_real.py — REAL OCR adapter for the bilingual validation.

Registers `tesseract-ocr`: renders PDF pages to images with PyMuPDF at a
configurable DPI and OCRs them with the system Tesseract binary.
self_confidence is Tesseract's own mean word confidence — a real signal,
not a constant. Config: {lang: "vie"|"eng", dpi: 150|300, max_pages: 3}.
"""

from __future__ import annotations

import time

import pymupdf
import pytesseract
from PIL import Image
from pytesseract import Output

from pa_adapters.base import AdapterSpec, ComponentAdapter
from pa_adapters.registry import register
from pa_adapters.types import ComponentResult


@register("tesseract-ocr")
class TesseractOcrAdapter(ComponentAdapter):
    spec = AdapterSpec(
        name="tesseract-ocr",
        requires_gpu=False,
        gpu_optional=True,
        estimated_ram_mb=800,
        supported_languages=None,
    )

    def process(self, input_text: str, config: dict, context: dict) -> ComponentResult:
        t0 = time.perf_counter()
        lang = config.get("lang", "eng")
        dpi = int(config.get("dpi", 300))
        max_pages = int(config.get("max_pages", 3))
        try:
            doc = pymupdf.open(input_text)
            page_texts: list[str] = []
            confs: list[float] = []
            for page in list(doc)[:max_pages]:
                pix = page.get_pixmap(dpi=dpi)
                img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                data = pytesseract.image_to_data(img, lang=lang, output_type=Output.DICT)
                lines: dict[tuple, list[str]] = {}
                order: list[tuple] = []
                for i, word in enumerate(data["text"]):
                    conf = float(data["conf"][i])
                    if conf < 0 or not word.strip():
                        continue
                    key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
                    if key not in lines:
                        lines[key] = []
                        order.append(key)
                    lines[key].append(word)
                    confs.append(conf)
                page_texts.append("\n".join(" ".join(lines[k]) for k in order))
            doc.close()
        except Exception as e:
            return ComponentResult(
                component="tesseract-ocr", success=False, error=f"tesseract: {e}"
            )
        text = "\n".join(page_texts)
        confidence = (sum(confs) / len(confs) / 100.0) if confs else 0.5
        context["last_self_confidence"] = confidence
        return ComponentResult(
            component="tesseract-ocr",
            output_text=text,
            success=True,
            latency_ms=(time.perf_counter() - t0) * 1000.0,
            self_confidence=confidence,
        )
