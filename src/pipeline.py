from typing import Optional

from src.extract import LLMConfig, extract_prescription, extract_visit
from src.load_text import load_transcript_text
from src.patient_sheet import render_patient_sheet
from src.prescription_render import render_prescription_html


def _config(llm_model: Optional[str], llm: Optional[LLMConfig]) -> LLMConfig:
    if llm is None:
        llm = LLMConfig()
    if llm_model:
        llm.ollama_model = llm_model
    return llm


def run_transcript_pipeline(transcript: str, llm: Optional[LLMConfig] = None) -> dict:
    llm = llm or LLMConfig()

    visit = extract_visit(transcript, cfg=llm)
    prescription = extract_prescription(transcript, cfg=llm)

    return {
        "transcript": transcript,
        "structured": visit.model_dump(),
        "prescription": prescription.model_dump(),
        "patient_sheet": render_patient_sheet(visit),
        "prescription_html": render_prescription_html(prescription),
        "llm_runs": list(llm.runs),
    }


def run_audio_pipeline(audio_path: str, llm_model: Optional[str] = None,
                       llm: Optional[LLMConfig] = None) -> dict:
    from src.transcribe import Transcriber  # heavy import, only for audio

    transcriber = Transcriber(model_size="turbo")
    transcript = transcriber.transcribe(audio_path, language="ro")
    return run_transcript_pipeline(transcript, _config(llm_model, llm))


def run_text_pipeline(text_path: str, llm_model: Optional[str] = None,
                      llm: Optional[LLMConfig] = None) -> dict:
    transcript = load_transcript_text(text_path)
    return run_transcript_pipeline(transcript, _config(llm_model, llm))


def run_pipeline(audio_path: str, llm_model: Optional[str] = None,
                 llm: Optional[LLMConfig] = None) -> dict:
    return run_audio_pipeline(audio_path, llm_model=llm_model, llm=llm)
