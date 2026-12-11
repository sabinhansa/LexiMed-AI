from src import config
from src.transcribe import Transcriber
from src.extract_ollama import extract_visit, extract_prescription
from src.patient_sheet import render_patient_sheet
from src.prescription_render import render_prescription_html
from src.load_text import load_transcript_text


def run_audio_pipeline(audio_path: str, llm_model: str = config.LLM_MODEL) -> dict:
    transcriber = Transcriber()
    transcript = transcriber.transcribe(audio_path, language="ro")

    visit = extract_visit(transcript, model_name=llm_model)
    prescription = extract_prescription(transcript, model_name=llm_model)

    patient_sheet = render_patient_sheet(visit)
    prescription_html = render_prescription_html(prescription)

    return {
        "transcript": transcript,
        "structured": visit.model_dump(),
        "prescription": prescription.model_dump(),
        "patient_sheet": patient_sheet,
        "prescription_html": prescription_html,
    }


def run_text_pipeline(text_path: str, llm_model: str = config.LLM_MODEL) -> dict:
    transcript = load_transcript_text(text_path)

    visit = extract_visit(transcript, model_name=llm_model)
    prescription = extract_prescription(transcript, model_name=llm_model)

    patient_sheet = render_patient_sheet(visit)
    prescription_html = render_prescription_html(prescription)

    return {
        "transcript": transcript,
        "structured": visit.model_dump(),
        "prescription": prescription.model_dump(),
        "patient_sheet": patient_sheet,
        "prescription_html": prescription_html,
    }


def run_pipeline(audio_path: str, llm_model: str = config.LLM_MODEL) -> dict:
    return run_audio_pipeline(audio_path, llm_model=llm_model)