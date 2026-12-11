from ollama import chat

from src import config
from src.prescription_schema import PrescriptionRomania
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


def extract_visit(transcript: str, model_name: str = config.LLM_MODEL) -> PatientVisit:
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


PRESCRIPTION_SYSTEM_PROMPT = """
Ești un asistent medical care extrage date pentru o rețetă medicală românească.

Reguli:
- Extrage DOAR informația spusă explicit.
- Nu inventa CNP, CID, coduri de boală, procente, categorii sau zile dacă nu sunt menționate.
- Dacă informația lipsește, lasă câmpul gol.
- Toate câmpurile trebuie returnate în limba română.
- Returnează exclusiv JSON valid conform schemei.
"""

def extract_prescription(transcript: str, model_name: str = config.LLM_MODEL) -> PrescriptionRomania:
    schema = PrescriptionRomania.model_json_schema()

    response = chat(
        model=model_name,
        messages=[
            {"role": "system", "content": PRESCRIPTION_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"""
Extrage datele necesare pentru completarea unei rețete medicale românești din transcriptul de mai jos.

Transcript:
{transcript}
"""
            },
        ],
        format=schema,
        options={"temperature": 0},
    )

    return PrescriptionRomania.model_validate_json(response.message.content)