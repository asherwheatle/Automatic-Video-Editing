"""Local speech to text with word times."""

from __future__ import annotations

import os
import site
from dataclasses import dataclass
from pathlib import Path

import numpy as np

GPU_MODEL = "large-v3-turbo"
CPU_MODEL = "small.en"


@dataclass(frozen=True)
class Word:
    text: str
    start: float
    end: float
    prob: float


def _add_cuda_dlls() -> None:
    """Windows does not search pip-installed NVIDIA libraries by default."""
    if os.name != "nt":
        return
    for root in site.getsitepackages():
        for folder in Path(root, "nvidia").glob("*/bin"):
            os.add_dll_directory(str(folder))
            os.environ["PATH"] = f"{folder}{os.pathsep}{os.environ['PATH']}"


def gpu_available() -> bool:
    import ctranslate2

    try:
        return ctranslate2.get_cuda_device_count() > 0
    except RuntimeError:
        return False


def _run(audio: np.ndarray, model: str, device: str, compute: str) -> list[Word]:
    from faster_whisper import WhisperModel

    threads = max(4, (os.cpu_count() or 4) // 2)
    whisper = WhisperModel(model, device=device, compute_type=compute, cpu_threads=threads)
    # The samples are given directly: the library's own file loader fails with current PyAV.
    # Do not use the batched pipeline: it lost up to 20 s of speech at the chunk limits.
    segments, _ = whisper.transcribe(
        audio, language="en", word_timestamps=True, beam_size=5,
        vad_filter=True, vad_parameters={"threshold": 0.3, "min_silence_duration_ms": 1500},
        condition_on_previous_text=False,
    )
    return [
        Word(w.word.strip(), round(float(w.start), 2), round(float(w.end), 2),
             round(float(w.probability), 3))
        for s in segments for w in (s.words or [])
    ]


def transcribe(
    audio: np.ndarray, device: str = "auto", model: str | None = None
) -> tuple[list[Word], str]:
    """Return the words and a description of the engine. Fall back to the CPU if the GPU fails."""
    if device == "cuda" or (device == "auto" and gpu_available()):
        _add_cuda_dlls()
        name = model or GPU_MODEL
        try:
            return _run(audio, name, "cuda", "int8_float16"), f"{name} (GPU)"
        except (RuntimeError, OSError) as error:
            if device == "cuda":
                raise
            print(f"GPU transcription failed ({error}). Using the CPU.")
            model = None
    name = model or CPU_MODEL
    return _run(audio, name, "cpu", "int8"), f"{name} (CPU)"
