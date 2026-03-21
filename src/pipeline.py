from src.transcribe import Transcriber
from src.extract_ollama import extract_visit
from src.patient_sheet import render_patient_sheet
from src.load_text import load_transcript_text


def run_audio_pipeline(audio_path: str, llm_model: str = "qwen3:8b") -> dict:
    transcriber = Transcriber(model_size="turbo")
    transcript = transcriber.transcribe(audio_path, language="ro")

    visit = extract_visit(transcript, model_name=llm_model)
    patient_sheet = render_patient_sheet(visit)

    return {
        "transcript": transcript,
        "structured": visit.model_dump(),
        "patient_sheet": patient_sheet,
    }


def run_text_pipeline(text_path: str, llm_model: str = "qwen3:8b") -> dict:
    transcript = load_transcript_text(text_path)

    visit = extract_visit(transcript, model_name=llm_model)
    patient_sheet = render_patient_sheet(visit)

    return {
        "transcript": transcript,
        "structured": visit.model_dump(),
        "patient_sheet": patient_sheet,
    }


def run_pipeline(audio_path: str, llm_model: str = "qwen3:8b") -> dict:
    return run_audio_pipeline(audio_path, llm_model=llm_model)