from faster_whisper import WhisperModel


class Transcriber:
    def __init__(self, model_size: str = "turbo"):
        self.model = WhisperModel(model_size, device="cpu", compute_type="int8")

    def transcribe(self, audio_path: str, language: str = "ro") -> str:
        segments, info = self.model.transcribe(
            audio_path,
            language=language,
            vad_filter=True,
            beam_size=5,
        )
        return " ".join(seg.text.strip() for seg in segments).strip()