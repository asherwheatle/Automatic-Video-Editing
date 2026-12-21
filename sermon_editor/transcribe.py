"""Local speech to text with word times."""

from __future__ import annotations

import os
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

import numpy as np

from .jobs import Progress
from .downloads import gpu_libraries
from .media import SAMPLE_RATE

GPU_MODEL = "large-v3-turbo"
CPU_MODEL = "large-v3-turbo"     # 2 times slower than small.en on a CPU, but it finds more verses


@dataclass(frozen=True)
class Word:
    text: str
    start: float
    end: float
    prob: float


_added: set[Path] = set()


def _add_cuda_dlls() -> None:
    """Windows does not search the downloaded NVIDIA libraries by default."""
    if os.name != "nt":
        return
    for folder in gpu_libraries():
        if folder not in _added:
            _added.add(folder)
            os.add_dll_directory(str(folder))
            os.environ["PATH"] = f"{folder}{os.pathsep}{os.environ['PATH']}"


def gpu_available() -> bool:
    """True if there is an NVIDIA card. The libraries can still be missing."""
    import ctranslate2

    try:
        return ctranslate2.get_cuda_device_count() > 0
    except RuntimeError:
        return False


def split_at_quiet(audio: np.ndarray, pieces: int, search: float = 15.0) -> list[int]:
    """Return the limits of the pieces. Each cut is at the quietest 0.3 s near an equal division."""
    step = SAMPLE_RATE // 10
    cuts = [0]
    for n in range(1, pieces):
        middle = len(audio) * n // pieces
        low = max(cuts[-1] + step, middle - int(search * SAMPLE_RATE))
        part = audio[low: middle + int(search * SAMPLE_RATE)]
        blocks = part[: len(part) // step * step].reshape(-1, step)
        if len(blocks) < 3:
            continue
        energy = np.convolve((blocks.astype(np.float64) ** 2).sum(axis=1), np.ones(3), "valid")
        cuts.append(low + int(energy.argmin()) * step + step * 3 // 2)
    return [*cuts, len(audio)]


def engine(device: str = "auto", model: str | None = None) -> tuple[str, str]:
    """The model and the device for a transcription."""
    if device == "cuda" or (device == "auto" and gpu_available() and gpu_libraries()):
        return model or GPU_MODEL, "cuda"
    return model or CPU_MODEL, "cpu"


def _run(audio: np.ndarray, model: str, device: str, compute: str, progress: Progress) -> list[Word]:
    from faster_whisper import WhisperModel

    # On a CPU, some pieces at the same time are faster than one piece with all threads.
    cores = os.cpu_count() or 4
    workers = 1 if device == "cuda" or len(audio) < 120 * SAMPLE_RATE else max(1, min(4, cores // 4))
    whisper = WhisperModel(model, device=device, compute_type=compute,
                           cpu_threads=min(4, cores), num_workers=workers)
    limits = split_at_quiet(audio, workers)
    done = [0.0] * workers     # seconds completed in each piece

    def one(number: int, piece: tuple[int, int]) -> list[Word]:
        start, end = piece
        offset = start / SAMPLE_RATE
        # Do not use the batched pipeline: it lost up to 20 s of speech at the chunk limits.
        # The samples are given directly: the library's own file loader fails with current PyAV.
        segments, _ = whisper.transcribe(
            audio[start:end], language="en", word_timestamps=True, beam_size=5,
            vad_filter=True, vad_parameters={"threshold": 0.3, "min_silence_duration_ms": 1500},
            condition_on_previous_text=False,
        )
        words = []
        for s in segments:
            words += [Word(w.word.strip(), round(float(w.start) + offset, 2),
                           round(float(w.end) + offset, 2), round(float(w.probability), 3))
                      for w in (s.words or [])]
            done[number] = float(s.end)
            progress.update(sum(done) * SAMPLE_RATE / len(audio))
        return words

    with ThreadPoolExecutor(workers) as pool:
        return [w for words in pool.map(one, range(workers), pairwise(limits)) for w in words]


def transcribe(
    audio: np.ndarray, device: str = "auto", model: str | None = None,
    progress: Progress | None = None, get_model: Callable[[str], Path] | None = None,
) -> tuple[list[Word], str]:
    """Return the words and a description of the engine. Fall back to the CPU if the GPU fails.

    `get_model` gives the folder of a model. It downloads the model if necessary.
    """
    progress = progress or Progress()
    find = get_model or (lambda name: Path(name))
    name, where = engine(device, model)
    if where == "cuda":
        _add_cuda_dlls()
        folder = str(find(name))        # a failed download is not a reason to use the CPU
        try:
            return _run(audio, folder, "cuda", "int8_float16", progress), f"{name} (GPU)"
        except (RuntimeError, OSError) as error:
            if device == "cuda":
                raise
            print(f"GPU transcription failed ({error}). Using the CPU.")
            name = model or CPU_MODEL
    return _run(audio, str(find(name)), "cpu", "int8", progress), f"{name} (CPU)"
