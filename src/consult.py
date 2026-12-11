"""One consultation, from recording to saved documents.

    audio  ──transcriere──▶ transcript ──codex──▶ record ──documente──▶ docs/*.html
                                                     └──▶ patient history (auto)

Runs in a background thread so the page answers at once; the page polls the
status. Every step writes to disk, so nothing is lost if the app is closed.
"""

from __future__ import annotations

import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Any, Dict, Optional

from src import store
from src.acts import ACT_BY_KEY, needed_acts, render_act
from src.consult_prompts import CONSULT_SYSTEM_PROMPT, consult_user_prompt
from src.consult_schema import ConsultationRecord
from src.extract import LLMConfig, generate

log = logging.getLogger(__name__)

# One at a time: Whisper and Codex both use the whole machine.
_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="leximed-consult")

STAGES = ["salvat", "transcriere", "codex", "documente", "gata"]


def submit(cid: str, llm: Optional[LLMConfig] = None) -> None:
    _pool.submit(_run_safely, cid, llm or LLMConfig())


def _run_safely(cid: str, llm: LLMConfig) -> None:
    try:
        process(cid, llm)
    except Exception as e:  # noqa: BLE001 - show any failure to the doctor
        log.exception("Consultation %s failed", cid)
        store.set_status(cid, "eroare", error=str(e) or e.__class__.__name__)


def _known_patient_text(patient: Optional[Dict[str, Any]]) -> str:
    if not patient:
        return ""
    parts = [store.display_name(patient)]
    if patient.get("cnp"):
        parts.append(f"CNP {patient['cnp']}")
    if patient.get("varsta"):
        parts.append(f"{patient['varsta']} ani")
    return ", ".join(p for p in parts if p)


def transcribe(cid: str) -> str:
    d = store.consult_dir(cid)
    transcript_file = d / "transcript.txt"
    if transcript_file.exists():
        return transcript_file.read_text(encoding="utf-8")
    audio = next(iter(sorted(d.glob("audio.*"))), None)
    if audio is None:
        raise RuntimeError("Nu există nici înregistrare, nici transcript pentru această consultație.")
    from src.transcribe import Transcriber  # heavy import, only for audio

    text = Transcriber().transcribe(str(audio), language="ro")
    if not text.strip():
        raise RuntimeError("Înregistrarea nu conține vorbire recunoscută. Verificați microfonul.")
    transcript_file.write_text(text, encoding="utf-8")
    return text


def process(cid: str, llm: LLMConfig) -> Dict[str, Any]:
    meta = store.get_meta(cid)
    if meta is None:
        raise KeyError(cid)
    d = store.consult_dir(cid)
    started = time.monotonic()

    store.set_status(cid, "transcriere")
    transcript = transcribe(cid)

    store.set_status(cid, "codex")
    chosen = store.get_patient(meta.get("patient_id", "")) if meta.get("patient_id") else None
    record = generate(
        ConsultationRecord, CONSULT_SYSTEM_PROMPT,
        consult_user_prompt(transcript, _known_patient_text(chosen)),
        task="consultatie", cfg=llm,
    )
    (d / "record.json").write_text(
        json.dumps(record.model_dump(), ensure_ascii=False, indent=2), encoding="utf-8")

    store.set_status(cid, "documente", llm_runs=list(llm.runs))
    identity = record.pacient.model_dump()
    patient = chosen or store.find_patient(identity)
    if patient is None:
        if not (identity.get("nume") or identity.get("prenume")):
            identity["nume"] = "Pacient nou"
            identity["prenume"] = datetime.now().strftime("%d.%m %H:%M")
        patient = store.create_patient(identity)
    else:
        # Fill what was missing; never overwrite what the doctor typed.
        patient = store.update_patient(patient["id"], identity, only_empty=True)

    doctor = store.get_profile()
    when = datetime.fromisoformat(meta["created_at"])
    docs_dir = d / "docs"
    docs_dir.mkdir(exist_ok=True)
    documents = []
    for key in needed_acts(record):
        html = render_act(key, record, patient, doctor, when)
        (docs_dir / f"{key}.html").write_text(html, encoding="utf-8")
        documents.append({"key": key, "label": ACT_BY_KEY[key]["label"], "hint": ACT_BY_KEY[key]["hint"]})

    store.attach_consultation(patient["id"], cid)
    return store.set_status(
        cid, "gata", patient_id=patient["id"], summary=record.rezumat,
        documents=documents, llm_runs=list(llm.runs),
        seconds=round(time.monotonic() - started, 1),
    )


def rerender(cid: str) -> None:
    """Re-render documents, e.g. after the doctor profile or patient data changed."""
    meta = store.get_meta(cid)
    raw = json.loads((store.consult_dir(cid) / "record.json").read_text(encoding="utf-8"))
    record = ConsultationRecord.model_validate(raw)
    patient = store.get_patient(meta["patient_id"]) or {}
    doctor = store.get_profile()
    when = datetime.fromisoformat(meta["created_at"])
    docs_dir = store.consult_dir(cid) / "docs"
    for doc in meta.get("documents", []):
        html = render_act(doc["key"], record, patient, doctor, when)
        # A document the doctor corrected by hand is never overwritten; only
        # the generated version kept for "revert" is refreshed.
        name = f"{doc['key']}.orig.html" if doc.get("edited") else f"{doc['key']}.html"
        (docs_dir / name).write_text(html, encoding="utf-8")
