import json
from ollama import chat
from src.schemas import PatientVisit


SYSTEM_PROMPT = """
Ești un asistent medical pentru medicina de familie din România.

Reguli:
- Extrage doar informația afirmată explicit în transcript.
- Nu inventa diagnostice, medicamente sau valori.
- Dacă o informație lipsește, lasă câmpul gol sau lista goală.
- Normalizează termenii medicali în română cât poți de fidel.
- Returnează exclusiv JSON valid conform schemei.
"""


def extract_visit(transcript: str, model_name: str = "qwen3:8b") -> PatientVisit:
    schema = PatientVisit.model_json_schema()

    user_prompt = f"""
Transcript consultație:
{transcript}

Extrage datele importante pentru fișa pacientului.
"""

    response = chat(
        model=model_name,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        format=schema,
        options={"temperature": 0},
    )

    return PatientVisit.model_validate_json(response.message.content)