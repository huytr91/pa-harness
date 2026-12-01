"""whisper_real.py — REAL adapter for the pa-harness validation experiment.

Registers `whisper-faster`: a faster-whisper (CTranslate2) ASR adapter.
Unlike the builtin mocks, this runs an actual Whisper model on CPU (int8)
and derives self_confidence from the model's own avg_logprob, so the
harness's relative-quality machinery consumes a real signal.

The adapter treats its input as a file path (the runner passes the sample
file path to the first pipeline step, same convention as pdf-native-parser).
Model size comes from the step config: {model: "tiny" | "base" | "small"}.
Models are cached per process; the first call for a size pays the
download + load cost (visible in run 0 / cold start, not in p50).
"""

from __future__ import annotations

import math
import time
import wave

import numpy as np

from pa_adapters.base import AdapterSpec, ComponentAdapter
from pa_adapters.registry import register
from pa_adapters.types import ComponentResult

_MODELS: dict = {}


def _decode_wav(path: str) -> np.ndarray:
    """Decode a 16-bit PCM WAV with the stdlib only.

    Bypasses faster-whisper's PyAV decode path (av.open metadata_errors
    kwarg breaks on PyAV >= 15) and returns the float32 mono array
    faster-whisper expects (16 kHz).
    """
    with wave.open(path, "rb") as w:
        n_channels, sampwidth, rate, n_frames = (
            w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes(),
        )
        raw = w.readframes(n_frames)
    if sampwidth != 2:
        raise ValueError(f"expected 16-bit PCM wav, got sampwidth={sampwidth}")
    audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if n_channels > 1:
        audio = audio.reshape(-1, n_channels).mean(axis=1)
    if rate != 16000:
        raise ValueError(f"expected 16000 Hz wav, got {rate} Hz")
    return audio


def _load(model_name: str):
    if model_name not in _MODELS:
        from faster_whisper import WhisperModel

        _MODELS[model_name] = WhisperModel(
            model_name, device="cpu", compute_type="int8"
        )
    return _MODELS[model_name]


@register("whisper-faster")
class FasterWhisperAdapter(ComponentAdapter):
    spec = AdapterSpec(
        name="whisper-faster",
        requires_gpu=False,
        gpu_optional=True,
        estimated_ram_mb=1600,
        supported_languages=None,
    )

    def process(self, input_text: str, config: dict, context: dict) -> ComponentResult:
        t0 = time.perf_counter()
        try:
            model = _load(config.get("model", "tiny"))
            audio = _decode_wav(input_text) if input_text.lower().endswith(".wav") else input_text
            segments, _info = model.transcribe(
                audio,
                language=config.get("lang", "vi"),
                beam_size=1,
                vad_filter=False,
            )
            texts, logps = [], []
            for seg in segments:
                texts.append(seg.text)
                logps.append(seg.avg_logprob)
        except Exception as e:  # model/download/runtime failure -> failed run, not a crash
            return ComponentResult(
                component="whisper-faster", success=False, error=f"whisper: {e}"
            )
        text = " ".join(texts).strip()
        confidence = math.exp(sum(logps) / len(logps)) if logps else 0.5
        context["last_self_confidence"] = confidence
        return ComponentResult(
            component="whisper-faster",
            output_text=text,
            success=True,
            latency_ms=(time.perf_counter() - t0) * 1000.0,
            self_confidence=confidence,
        )
