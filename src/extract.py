"""Structured extraction with a selectable backend.

backend = "codex"  -> Codex CLI only (error if it fails)
backend = "ollama" -> local Ollama only
backend = "auto"   -> Codex first, Ollama if Codex is missing or fails (default)

The default can be set with LEXIMED_LLM_BACKEND; the Codex model with
LEXIMED_CODEX_MODEL (empty = whatever ~/.codex/config.toml chooses).
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple, Type, TypeVar

from pydantic import BaseModel

from src import codex_backend
from src.extract_ollama import DEFAULT_OLLAMA_MODEL, ollama_structured
from src.prescription_schema import PrescriptionRomania
from src.prompts import (
    PRESCRIPTION_SYSTEM_PROMPT,
    VISIT_SYSTEM_PROMPT,
    prescription_user_prompt,
    visit_user_prompt,
)
from src.schemas import PatientVisit

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

BACKENDS = ("auto", "codex", "ollama")


@dataclass
class LLMConfig:
    backend: str = field(default_factory=lambda: os.environ.get("LEXIMED_LLM_BACKEND", "auto"))
    codex_model: Optional[str] = field(default_factory=lambda: os.environ.get("LEXIMED_CODEX_MODEL") or None)
    codex_reasoning_effort: Optional[str] = field(
        default_factory=lambda: os.environ.get("LEXIMED_CODEX_EFFORT") or None)
    ollama_model: str = DEFAULT_OLLAMA_MODEL
    # Filled as calls run: one entry per extraction.
    runs: List[Dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.backend not in BACKENDS:
            raise ValueError(f"backend trebuie să fie unul din {BACKENDS}, nu {self.backend!r}")


def generate(model_cls: Type[T], system_prompt: str, user_prompt: str, task: str,
             cfg: Optional[LLMConfig] = None) -> T:
    cfg = cfg or LLMConfig()
    fallback_reason = ""

    if cfg.backend in ("codex", "auto"):
        if cfg.backend == "auto" and not codex_backend.codex_available():
            fallback_reason = "Codex CLI nu este instalat"
        else:
            try:
                obj, usage = codex_backend.generate_structured(
                    model_cls, system_prompt, user_prompt, task=task,
                    codex_model=cfg.codex_model,
                    reasoning_effort=cfg.codex_reasoning_effort,
                )
                cfg.runs.append({"task": task, "backend": "codex",
                                 "model": cfg.codex_model or "implicit", **usage.to_dict()})
                return obj
            except Exception as e:  # noqa: BLE001 - any Codex failure may fall back
                if cfg.backend == "codex":
                    raise
                fallback_reason = str(e)
                log.warning("Codex a eșuat pentru %s, folosesc Ollama: %s", task, e)

    obj = ollama_structured(model_cls, system_prompt, user_prompt, cfg.ollama_model)
    run = {"task": task, "backend": "ollama", "model": cfg.ollama_model}
    if fallback_reason:
        run["fallback_reason"] = fallback_reason
    cfg.runs.append(run)
    return obj


def extract_visit(transcript: str, cfg: Optional[LLMConfig] = None) -> PatientVisit:
    return generate(PatientVisit, VISIT_SYSTEM_PROMPT, visit_user_prompt(transcript),
                    task="fisa_pacient", cfg=cfg)


def extract_prescription(transcript: str, cfg: Optional[LLMConfig] = None) -> PrescriptionRomania:
    return generate(PrescriptionRomania, PRESCRIPTION_SYSTEM_PROMPT, prescription_user_prompt(transcript),
                    task="reteta", cfg=cfg)
