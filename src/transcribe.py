from typing import Union

import numpy as np
from faster_whisper import WhisperModel


class Transcriber:
    def __init__(self, model_size: str = "turbo"):
        self.model_size = model_size
        self.model = WhisperModel(model_size, device="cpu", compute_type="int8")

    def transcribe(self, audio: Union[str, np.ndarray], language: str = "ro") -> str:
        """Transcribe an audio file path or a 16 kHz float32 waveform."""
        segments, info = self.model.transcribe(
            audio,
            language=language,
            vad_filter=True,
            beam_size=5,
        )
        return " ".join(seg.text.strip() for seg in segments).strip()