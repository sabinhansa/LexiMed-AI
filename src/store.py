"""Patient history on disk, saved automatically after every consultation.

data/
  doctor_profile.json                 unit, parafa, contract: typed once
  patients/<pid>.json                 identity + list of consultation ids
  consultations/<cid>/meta.json       status, patient, timestamps, documents
  consultations/<cid>/audio.<ext>     the recording
  consultations/<cid>/transcript.txt
  consultations/<cid>/record.json     what Codex returned
  consultations/<cid>/docs/<act>.html printable documents

Plain JSON files: easy to back up, nothing to install.
"""

from __future__ import annotations

import json
import os
import re
import threading
import unicodedata
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from src import config

ROOT = Path(os.environ.get("LEXIMED_STORE") or config.DATA_DIR)
PATIENTS = ROOT / "patients"
CONSULTS = ROOT / "consultations"
TRASH = ROOT / "trash"  # deleted consultations, kept so a delete can be undone
PROFILE = ROOT / "doctor_profile.json"

_lock = threading.RLock()

DEFAULT_PROFILE: Dict[str, str] = {
    "nume_medic": "",
    "cod_parafa": "",
    "specialitate": "Medicină de familie",
    "unitate": "",
    "adresa_unitate": "",
    "cui": "",
    "casa_asigurari": "CAS MB București",
    "nr_contract": "",
}


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _new_id() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]


def _read(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def _write(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)  # atomic, so a crash never leaves half a file


def _safe(id_: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", id_ or ""):
        raise KeyError(id_)
    return id_


def fold(text: str) -> str:
    """Lowercase without diacritics: 'Ștefănescu' matches 'stefanescu'."""
    norm = unicodedata.normalize("NFKD", text or "")
    return " ".join("".join(c for c in norm if not unicodedata.combining(c)).lower().split())


def clean_cnp(text: str) -> str:
    digits = re.sub(r"\D", "", text or "")
    return digits if len(digits) == 13 else ""


# --------------------------------------------------------------------------- #
# Doctor profile
# --------------------------------------------------------------------------- #

def get_profile() -> Dict[str, str]:
    return {**DEFAULT_PROFILE, **(_read(PROFILE, {}) or {})}


def save_profile(data: Dict[str, Any]) -> Dict[str, str]:
    with _lock:
        profile = get_profile()
        for k in DEFAULT_PROFILE:
            if k in data:
                profile[k] = str(data[k] or "").strip()
        _write(PROFILE, profile)
        return profile


# --------------------------------------------------------------------------- #
# Patients
# --------------------------------------------------------------------------- #

def _patient_path(pid: str) -> Path:
    return PATIENTS / f"{_safe(pid)}.json"


def get_patient(pid: str) -> Optional[Dict[str, Any]]:
    try:
        return _read(_patient_path(pid))
    except KeyError:
        return None


def list_patients() -> List[Dict[str, Any]]:
    out = []
    for p in PATIENTS.glob("*.json"):
        data = _read(p)
        if data:
            out.append(data)
    out.sort(key=lambda p: p.get("updated_at", ""), reverse=True)
    return out


def display_name(p: Dict[str, Any]) -> str:
    return " ".join(x for x in (p.get("nume", ""), p.get("prenume", "")) if x).strip()


def create_patient(fields: Dict[str, Any]) -> Dict[str, Any]:
    with _lock:
        pid = _new_id()
        patient = {
            "id": pid,
            "nume": str(fields.get("nume", "")).strip(),
            "prenume": str(fields.get("prenume", "")).strip(),
            "cnp": clean_cnp(str(fields.get("cnp", ""))),
            "data_nasterii": str(fields.get("data_nasterii", "")).strip(),
            "varsta": str(fields.get("varsta", "")).strip(),
            "sex": str(fields.get("sex", "")).strip(),
            "adresa": str(fields.get("adresa", "")).strip(),
            "created_at": now(),
            "updated_at": now(),
            "consultations": [],
        }
        _write(_patient_path(pid), patient)
        return patient


def update_patient(pid: str, fields: Dict[str, Any], only_empty: bool = False) -> Dict[str, Any]:
    """Set identity fields. only_empty=True fills gaps without overwriting what the doctor typed."""
    with _lock:
        patient = get_patient(pid)
        if patient is None:
            raise KeyError(pid)
        for k in ("nume", "prenume", "cnp", "data_nasterii", "varsta", "sex", "adresa"):
            if k not in fields:
                continue
            value = clean_cnp(str(fields[k])) if k == "cnp" else str(fields[k] or "").strip()
            if only_empty and (patient.get(k) or not value):
                continue
            patient[k] = value
        patient["updated_at"] = now()
        _write(_patient_path(pid), patient)
        return patient


def find_patient(identity: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Match by CNP first, then by full name (diacritics and case ignored)."""
    cnp = clean_cnp(identity.get("cnp", ""))
    name = fold(f"{identity.get('nume', '')} {identity.get('prenume', '')}")
    rev = fold(f"{identity.get('prenume', '')} {identity.get('nume', '')}")
    for p in list_patients():
        if cnp and p.get("cnp") == cnp:
            return p
    if name:
        for p in list_patients():
            pn = fold(f"{p.get('nume', '')} {p.get('prenume', '')}")
            if pn and pn in (name, rev):
                return p
    return None


def attach_consultation(pid: str, cid: str) -> None:
    with _lock:
        patient = get_patient(pid)
        if patient is None:
            raise KeyError(pid)
        if cid not in patient["consultations"]:
            patient["consultations"].insert(0, cid)
        patient["updated_at"] = now()
        _write(_patient_path(pid), patient)


def detach_consultation(pid: str, cid: str) -> None:
    with _lock:
        patient = get_patient(pid)
        if patient and cid in patient["consultations"]:
            patient["consultations"].remove(cid)
            _write(_patient_path(pid), patient)


# --------------------------------------------------------------------------- #
# Consultations
# --------------------------------------------------------------------------- #

def consult_dir(cid: str) -> Path:
    return CONSULTS / _safe(cid)


def new_consultation(patient_id: str = "", source: str = "audio") -> Dict[str, Any]:
    cid = _new_id()
    meta = {
        "id": cid,
        "patient_id": patient_id,
        "source": source,
        "status": "salvat",
        "error": "",
        "created_at": now(),
        "updated_at": now(),
        "duration_s": 0,
        "summary": "",
        "documents": [],
        "llm_runs": [],
    }
    save_meta(meta)
    return meta


def get_meta(cid: str) -> Optional[Dict[str, Any]]:
    try:
        return _read(consult_dir(cid) / "meta.json")
    except KeyError:
        return None


def save_meta(meta: Dict[str, Any]) -> None:
    meta["updated_at"] = now()
    _write(consult_dir(meta["id"]) / "meta.json", meta)


def set_status(cid: str, status: str, **extra: Any) -> Dict[str, Any]:
    with _lock:
        meta = get_meta(cid) or {"id": cid}
        meta["status"] = status
        meta.update(extra)
        save_meta(meta)
        return meta


FINISHED = ("gata", "eroare")


def trash_consultation(cid: str) -> Dict[str, Any]:
    """Delete a consultation: unlink it from its patient and move its folder to trash/."""
    import shutil

    with _lock:
        meta = get_meta(cid)
        if meta is None:
            raise KeyError(cid)
        if meta.get("status") not in FINISHED:
            raise RuntimeError("busy")
        if meta.get("patient_id"):
            detach_consultation(meta["patient_id"], cid)
        TRASH.mkdir(parents=True, exist_ok=True)
        dest = TRASH / _safe(cid)
        if dest.exists():
            shutil.rmtree(dest)
        shutil.move(str(consult_dir(cid)), str(dest))
        return meta


def restore_consultation(cid: str) -> Dict[str, Any]:
    """Undo trash_consultation: move the folder back and relink it, in date order."""
    import shutil

    with _lock:
        src = TRASH / _safe(cid)
        if not src.exists():
            raise KeyError(cid)
        shutil.move(str(src), str(consult_dir(cid)))
        meta = get_meta(cid) or {}
        pid = meta.get("patient_id")
        patient = get_patient(pid) if pid else None
        if patient is not None:
            ids = [c for c in patient["consultations"] if c != cid] + [cid]
            dated = {c: (get_meta(c) or {}).get("created_at", "") for c in ids}
            patient["consultations"] = sorted(ids, key=lambda c: dated[c], reverse=True)
            patient["updated_at"] = now()
            _write(_patient_path(pid), patient)
        return meta


def trash_patient(pid: str) -> Dict[str, Any]:
    """Delete a patient and all their consultations into trash/patients/<pid>/."""
    import shutil

    with _lock:
        patient = get_patient(pid)
        if patient is None:
            raise KeyError(pid)
        cids = [c for c in patient.get("consultations", []) if consult_dir(c).exists()]
        if any((get_meta(c) or {}).get("status") not in FINISHED for c in cids):
            raise RuntimeError("busy")
        box = TRASH / "patients" / _safe(pid)
        if box.exists():
            shutil.rmtree(box)
        (box / "consultations").mkdir(parents=True)
        for c in cids:
            shutil.move(str(consult_dir(c)), str(box / "consultations" / _safe(c)))
        shutil.move(str(_patient_path(pid)), str(box / "patient.json"))
        return patient


def restore_patient(pid: str) -> Dict[str, Any]:
    """Undo trash_patient."""
    import shutil

    with _lock:
        box = TRASH / "patients" / _safe(pid)
        if not (box / "patient.json").exists():
            raise KeyError(pid)
        PATIENTS.mkdir(parents=True, exist_ok=True)
        CONSULTS.mkdir(parents=True, exist_ok=True)
        for d in (box / "consultations").iterdir():
            shutil.move(str(d), str(CONSULTS / d.name))
        shutil.move(str(box / "patient.json"), str(_patient_path(pid)))
        shutil.rmtree(box, ignore_errors=True)
        return get_patient(pid) or {}


def get_consultation(cid: str) -> Optional[Dict[str, Any]]:
    meta = get_meta(cid)
    if meta is None:
        return None
    d = consult_dir(cid)
    transcript = d / "transcript.txt"
    meta = dict(meta)
    meta["transcript"] = transcript.read_text(encoding="utf-8") if transcript.exists() else ""
    meta["record"] = _read(d / "record.json")
    return meta
