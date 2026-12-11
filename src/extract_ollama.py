"""Local fallback: structured extraction through Ollama."""

from typing import Type, TypeVar

from pydantic import BaseModel

from src import config
from src.prescription_schema import PrescriptionRomania
from src.prompts import (
    PRESCRIPTION_SYSTEM_PROMPT,
    VISIT_SYSTEM_PROMPT,
    prescription_user_prompt,
    visit_user_prompt,
)
from src.schemas import PatientVisit

T = TypeVar("T", bound=BaseModel)

DEFAULT_OLLAMA_MODEL = config.LLM_MODEL


def ollama_structured(model_cls: Type[T], system_prompt: str, user_prompt: str,
                      model_name: str = DEFAULT_OLLAMA_MODEL) -> T:
    from ollama import chat  # imported lazily so Codex-only setups don't need it

    response = chat(
        model=model_name,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        format=model_cls.model_json_schema(),
        options={"temperature": 0},
    )
    return model_cls.model_validate_json(response.message.content)


def extract_visit(transcript: str, model_name: str = DEFAULT_OLLAMA_MODEL) -> PatientVisit:
    return ollama_structured(PatientVisit, VISIT_SYSTEM_PROMPT, visit_user_prompt(transcript), model_name)


def extract_prescription(transcript: str, model_name: str = DEFAULT_OLLAMA_MODEL) -> PrescriptionRomania:
    return ollama_structured(PrescriptionRomania, PRESCRIPTION_SYSTEM_PROMPT,
                             prescription_user_prompt(transcript), model_name)
