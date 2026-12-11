"""LexiMed web app: the page in web/ and a small JSON API.

    python server.py            # http://127.0.0.1:8000, opens the browser
    LEXIMED_DEV=1 python server.py   # also reloads the page when web/ changes

Everything stays on this computer: recordings, transcripts and documents are
saved under data/, and generation goes through the local Codex CLI login.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import json
import os
import re
import threading
import webbrowser
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from src import config, consult, store
from src.acts import ACT_BY_KEY, ACTS
from src.codex_backend import codex_available
from src.extract import BACKENDS, LLMConfig

WEB = config.ROOT_DIR / "web"
SETTINGS = store.ROOT / "settings.json"
DEV = os.environ.get("LEXIMED_DEV") == "1"
AUDIO_EXT = {".webm", ".ogg", ".mp4", ".m4a", ".mp3", ".wav", ".aac", ".flac", ".mpeg", ".opus"}



@asynccontextmanager
async def lifespan(_app: FastAPI):
    resume_unfinished()
    yield


app = FastAPI(title="LexiMed", docs_url=None, redoc_url=None, lifespan=lifespan)


# --------------------------------------------------------------------------- #
# Settings (generation engine)
# --------------------------------------------------------------------------- #

def get_settings() -> Dict[str, Any]:
    base = {"backend": os.environ.get("LEXIMED_LLM_BACKEND", "auto"),
            "codex_model": os.environ.get("LEXIMED_CODEX_MODEL", ""),
            "effort": os.environ.get("LEXIMED_CODEX_EFFORT", "low"),
            "text_size": "normal", "theme": "light"}
    try:
        base.update(json.loads(SETTINGS.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError):
        pass
    return base


def llm_config() -> LLMConfig:
    s = get_settings()
    backend = s.get("backend") if s.get("backend") in BACKENDS else "auto"
    cfg = LLMConfig(backend=backend)
    cfg.codex_model = s.get("codex_model") or cfg.codex_model
    effort = s.get("effort") or ""
    cfg.codex_reasoning_effort = None if effort in ("", "implicit") else effort
    return cfg


# --------------------------------------------------------------------------- #
# API
# --------------------------------------------------------------------------- #

def _patient_card(p: Dict[str, Any]) -> Dict[str, Any]:
    last = store.get_meta(p["consultations"][0]) if p.get("consultations") else None
    return {
        "id": p["id"], "name": store.display_name(p) or "Fără nume", "cnp": p.get("cnp", ""),
        "varsta": p.get("varsta", ""), "sex": p.get("sex", ""),
        "visits": len(p.get("consultations", [])),
        "last_visit": (last or {}).get("created_at", p.get("created_at", "")),
        "last_summary": (last or {}).get("summary", ""),
    }


@app.get("/api/health")
def health() -> Dict[str, Any]:
    return {"ok": True, "codex": codex_available(), "dev": DEV,
            "acts": [{"key": a["key"], "label": a["label"], "hint": a["hint"]} for a in ACTS]}


@app.get("/api/patients")
def patients(q: str = "") -> Any:
    needle = store.fold(q)
    digits = re.sub(r"\D", "", q)
    out = []
    for p in store.list_patients():
        name = store.fold(store.display_name(p))
        if needle and needle not in name and not (digits and digits in p.get("cnp", "")):
            continue
        out.append(_patient_card(p))
    return out


@app.post("/api/patients")
def create_patient(body: Dict[str, Any]) -> Any:
    return store.create_patient(body)


@app.get("/api/patients/{pid}")
def patient(pid: str) -> Any:
    p = store.get_patient(pid)
    if p is None:
        raise HTTPException(404, "Pacient inexistent")
    visits = [m for m in (store.get_meta(c) for c in p.get("consultations", [])) if m]
    return {**p, "name": store.display_name(p), "visits": visits}


@app.patch("/api/patients/{pid}")
def edit_patient(pid: str, body: Dict[str, Any]) -> Any:
    try:
        p = store.update_patient(pid, body)
    except KeyError:
        raise HTTPException(404, "Pacient inexistent")
    for cid in p.get("consultations", []):
        try:
            consult.rerender(cid)
        except Exception:  # noqa: BLE001 - old consults may lack a record
            pass
    return p


@app.delete("/api/patients/{pid}")
def delete_patient(pid: str) -> Any:
    try:
        store.trash_patient(pid)
    except KeyError:
        raise HTTPException(404, "Pacient inexistent")
    except RuntimeError:
        raise HTTPException(409, "O consultație a pacientului încă se procesează. Ștergeți după ce se termină.")
    return {"ok": True}


@app.post("/api/patients/{pid}/restore")
def restore_patient(pid: str) -> Any:
    try:
        store.restore_patient(pid)
    except KeyError:
        raise HTTPException(404, "Pacientul nu mai poate fi recuperat")
    return {"ok": True}


@app.post("/api/consultations")
async def new_consultation(
    audio: Optional[UploadFile] = File(None),
    transcript: str = Form(""),
    patient_id: str = Form(""),
    duration_s: float = Form(0),
) -> Any:
    if patient_id and store.get_patient(patient_id) is None:
        patient_id = ""
    if audio is None and not transcript.strip():
        raise HTTPException(400, "Trimiteți o înregistrare sau un transcript.")
    if audio is not None:
        suffix = Path(audio.filename or "").suffix.lower()
        ctype = (audio.content_type or "").split(";")[0]
        if suffix not in AUDIO_EXT:
            suffix = {"audio/webm": ".webm", "audio/ogg": ".ogg", "audio/mp4": ".mp4",
                      "audio/mpeg": ".mp3", "audio/wav": ".wav", "audio/x-wav": ".wav",
                      "audio/aac": ".aac"}.get(ctype, ".webm")
        # A plain text file is accepted too and treated as a transcript.
        if suffix in (".txt",) or ctype.startswith("text/"):
            transcript = (await audio.read()).decode("utf-8", "replace")
            audio = None

    meta = store.new_consultation(patient_id, source="audio" if audio else "text")
    d = store.consult_dir(meta["id"])
    if audio is not None:
        with (d / f"audio{suffix}").open("wb") as f:
            while chunk := await audio.read(1 << 20):
                f.write(chunk)
    else:
        (d / "transcript.txt").write_text(transcript.strip(), encoding="utf-8")
    meta = store.set_status(meta["id"], "salvat", duration_s=round(duration_s))
    consult.submit(meta["id"], llm_config())
    return meta


@app.get("/api/consultations/{cid}")
def consultation(cid: str) -> Any:
    c = store.get_consultation(cid)
    if c is None:
        raise HTTPException(404, "Consultație inexistentă")
    return c


@app.delete("/api/consultations/{cid}")
def delete_consultation(cid: str) -> Any:
    try:
        meta = store.trash_consultation(cid)
    except KeyError:
        raise HTTPException(404, "Consultație inexistentă")
    except RuntimeError:
        raise HTTPException(409, "Consultația încă se procesează. Ștergeți-o după ce se termină.")
    return {"ok": True, "patient_id": meta.get("patient_id", "")}


@app.post("/api/consultations/{cid}/restore")
def restore_consultation(cid: str) -> Any:
    try:
        meta = store.restore_consultation(cid)
    except KeyError:
        raise HTTPException(404, "Consultația nu mai poate fi recuperată")
    return {"ok": True, "patient_id": meta.get("patient_id", "")}


@app.post("/api/consultations/{cid}/retry")
def retry(cid: str) -> Any:
    meta = store.get_meta(cid)
    if meta is None:
        raise HTTPException(404, "Consultație inexistentă")
    meta = store.set_status(cid, "salvat", error="")
    consult.submit(cid, llm_config())
    return meta


@app.get("/api/consultations/{cid}/docs/{key}")
def document(cid: str, key: str) -> Any:
    if key not in ACT_BY_KEY:
        raise HTTPException(404, "Document inexistent")
    try:
        path = store.consult_dir(cid) / "docs" / f"{key}.html"
    except KeyError:
        raise HTTPException(404, "Consultație inexistentă")
    if not path.exists():
        raise HTTPException(404, "Document inexistent")
    return FileResponse(path, media_type="text/html; charset=utf-8",
                        headers={"Cache-Control": "no-store"})


# --------------------------------------------------------------------------- #
# Documents the doctor corrected by hand
# --------------------------------------------------------------------------- #

MAX_DOC_BYTES = 2 << 20
_SCRIPT = re.compile(r"<script\b.*?</script\s*>", re.I | re.S)
_HANDLER = re.compile(r"""\son[a-z]+\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)""", re.I)
_EDITABLE = re.compile(r"""\scontenteditable(\s*=\s*("[^"]*"|'[^']*'|[^\s>]+))?""", re.I)


def clean_doc_html(html: str) -> str:
    """Keep what the doctor typed; drop anything that could run in the page."""
    html = _SCRIPT.sub("", html)
    html = _HANDLER.sub("", html)
    html = _EDITABLE.sub("", html)
    if not html.lstrip().lower().startswith("<!doctype"):
        html = "<!DOCTYPE html>\n" + html
    return html


def _doc_entry(cid: str, key: str) -> tuple[Dict[str, Any], Dict[str, Any], Path]:
    if key not in ACT_BY_KEY:
        raise HTTPException(404, "Document inexistent")
    meta = store.get_meta(cid)
    if meta is None:
        raise HTTPException(404, "Consultație inexistentă")
    doc = next((d for d in meta.get("documents", []) if d.get("key") == key), None)
    path = store.consult_dir(cid) / "docs" / f"{key}.html"
    if doc is None or not path.exists():
        raise HTTPException(404, "Document inexistent")
    return meta, doc, path


@app.put("/api/consultations/{cid}/docs/{key}")
def save_document(cid: str, key: str, body: Dict[str, Any]) -> Any:
    html = str(body.get("html") or "")
    if not html.strip() or len(html.encode("utf-8")) > MAX_DOC_BYTES:
        raise HTTPException(400, "Documentul este gol sau prea mare.")
    meta, doc, path = _doc_entry(cid, key)
    original = path.with_name(f"{key}.orig.html")
    if not original.exists():  # keep what Codex wrote, so the doctor can go back to it
        original.write_bytes(path.read_bytes())
    path.write_text(clean_doc_html(html), encoding="utf-8")
    doc.update(edited=True, edited_at=store.now())
    return store.set_status(cid, meta["status"], documents=meta["documents"])


@app.delete("/api/consultations/{cid}/docs/{key}/edits")
def revert_document(cid: str, key: str) -> Any:
    meta, doc, path = _doc_entry(cid, key)
    original = path.with_name(f"{key}.orig.html")
    if original.exists():
        original.replace(path)
    doc.pop("edited", None)
    doc.pop("edited_at", None)
    return store.set_status(cid, meta["status"], documents=meta["documents"])


@app.get("/api/consultations/{cid}/docs/{key}/pdf")
def document_pdf(cid: str, key: str) -> Any:
    from src.pdf_export import PdfExportUnavailable, html_to_pdf

    meta, doc, path = _doc_entry(cid, key)
    pdf = path.with_suffix(".pdf")
    if not pdf.exists() or pdf.stat().st_mtime < path.stat().st_mtime:
        try:
            html_to_pdf(path.read_text(encoding="utf-8"), str(pdf))
        except PdfExportUnavailable as e:
            raise HTTPException(503, str(e))
    patient = store.get_patient(meta.get("patient_id", "")) or {}
    who = store.fold(store.display_name(patient)).replace(" ", "-") or "pacient"
    day = meta.get("created_at", "")[:10]
    return FileResponse(pdf, media_type="application/pdf",
                        filename=f"{key}_{who}_{day}.pdf")


@app.post("/api/bundle/pdf")
def bundle_pdf(body: Dict[str, Any]) -> Any:
    """Many documents (from one or more consultations) as one PDF, to print or save."""
    import tempfile

    from src.pdf_export import PdfExportUnavailable, htmls_to_pdf

    items = body.get("items") or []
    if not items or len(items) > 60:
        raise HTTPException(400, "Alegeți între 1 și 60 de documente")
    htmls, pids = [], set()
    for it in items:
        meta, _doc, path = _doc_entry(str(it.get("cid", "")), str(it.get("key", "")))
        htmls.append(path.read_text(encoding="utf-8"))
        pids.add(meta.get("patient_id", ""))
    out = Path(tempfile.mkdtemp(prefix="leximed-")) / "acte.pdf"
    try:
        htmls_to_pdf(htmls, str(out))
    except PdfExportUnavailable as e:
        raise HTTPException(503, str(e))
    patient = store.get_patient(next(iter(pids))) if len(pids) == 1 else None
    who = store.fold(store.display_name(patient)).replace(" ", "-") if patient else "pacienti"
    return FileResponse(out, media_type="application/pdf",
                        filename=f"acte_{who}_{len(htmls)}-documente.pdf")


@app.get("/api/profile")
def profile() -> Any:
    return store.get_profile()


@app.put("/api/profile")
def save_profile(body: Dict[str, Any]) -> Any:
    return store.save_profile(body)


@app.get("/api/settings")
def settings() -> Any:
    return get_settings()


@app.put("/api/settings")
def save_settings(body: Dict[str, Any]) -> Any:
    s = get_settings()
    for k in ("backend", "codex_model", "effort", "text_size", "theme"):
        if k in body:
            s[k] = str(body[k] or "")
    if s["backend"] not in BACKENDS:
        raise HTTPException(400, "Motor necunoscut")
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
    return s


@app.get("/api/usage")
def usage() -> Any:
    from src.codex_usage import load_codex_usage

    u = load_codex_usage(days=7)
    return {
        "found": u.found,
        "plan": u.plan_type,
        "limits": [{"label": w.label, "percent": round(w.current_percent),
                    "resets_at": w.resets_at.isoformat() if w.resets_at else ""} for w in u.limits],
        "seen_at": u.limits_seen_at.isoformat() if u.limits_seen_at else "",
        "today": u.tokens_since(1),
        "week": u.tokens_since(7),
        "days": [{"day": d.day.isoformat(), "tokens": d.total_tokens} for d in u.days],
        "app_runs": len(u.app_runs),
        "app_tokens": u.app_tokens,
    }


# --------------------------------------------------------------------------- #
# Live reload for development: the page listens and reloads on any web/ change
# --------------------------------------------------------------------------- #

def _web_stamp() -> float:
    return max((p.stat().st_mtime for p in WEB.rglob("*") if p.is_file()), default=0)


@app.get("/api/dev/reload")
async def dev_reload() -> Any:
    if not DEV:
        raise HTTPException(404)

    async def events():
        last = _web_stamp()
        yield "retry: 1000\n\n"
        while True:
            await asyncio.sleep(0.4)
            stamp = _web_stamp()
            if stamp != last:
                last = stamp
                yield "data: reload\n\n"

    return StreamingResponse(events(), media_type="text/event-stream")


@app.get("/")
def index() -> Any:
    return HTMLResponse((WEB / "index.html").read_text(encoding="utf-8"),
                        headers={"Cache-Control": "no-store"})


app.mount("/", StaticFiles(directory=WEB), name="web")


def resume_unfinished() -> None:
    """Finish consultations interrupted by closing the app."""
    if not store.CONSULTS.exists():
        return
    for d in sorted(store.CONSULTS.iterdir()):
        meta = store.get_meta(d.name)
        if meta and meta.get("status") in ("salvat", "transcriere", "codex", "documente"):
            consult.submit(d.name, llm_config())


def main() -> None:
    import uvicorn

    host = os.environ.get("LEXIMED_HOST", "127.0.0.1")
    port = int(os.environ.get("LEXIMED_PORT", "8000"))
    if os.environ.get("LEXIMED_NO_BROWSER") != "1":
        threading.Timer(1.2, lambda: webbrowser.open(f"http://{host}:{port}")).start()
    uvicorn.run(app, host=host, port=port, log_level="warning")


if __name__ == "__main__":
    main()
