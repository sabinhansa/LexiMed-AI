import os
from functools import lru_cache

from faster_whisper import WhisperModel

from src import config


def _default_threads() -> int:
    if config.WHISPER_CPU_THREADS > 0:
        return config.WHISPER_CPU_THREADS
    # Use the performance cores on Apple Silicon, leave a little headroom.
    return max(1, (os.cpu_count() or 4) - 2)


@lru_cache(maxsize=2)
def _load_model(model_size: str, device: str, compute_type: str) -> WhisperModel:
    return WhisperModel(
        model_size,
        device=device,
        compute_type=compute_type,
        cpu_threads=_default_threads(),
    )


class Transcriber:
    def __init__(
        self,
        model_size: str = config.WHISPER_MODEL,
        device: str = config.WHISPER_DEVICE,
        compute_type: str = config.WHISPER_COMPUTE_TYPE,
    ):
        # Cached so Streamlit reruns don't reload the model from disk.
        self.model = _load_model(model_size, device, compute_type)

    def transcribe(self, audio_path: str, language: str = "ro") -> str:
        segments, info = self.model.transcribe(
            audio_path,
            language=language,
            vad_filter=True,
            beam_size=5,
        )
        return " ".join(seg.text.strip() for seg in segments).strip()
