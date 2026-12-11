"""End-to-end check of the web API without Whisper or a real Codex login.

    python -m pytest tests -q
"""

import importlib
import time

import pytest


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("LEXIMED_STORE", str(tmp_path))
    monkeypatch.setenv("LEXIMED_NO_BROWSER", "1")
    from src import store
    importlib.reload(store)
    from src import consult
    importlib.reload(consult)
    from src.consult_schema import ConsultationRecord

    def fake_generate(model_cls, system, user, task, cfg=None):
        assert "Nu ești medic" in system  # the scribe rules are always sent
        return ConsultationRecord.model_validate({
            "rezumat": "Pacientul a relatat tuse. Medicul a acordat concediu 3 zile.",
            "pacient": {"nume": "Ștefănescu", "prenume": "Ion", "cnp": "1800101 400 123"},
            "acte": {"concediu_medical": {"necesar": True, "cod_indemnizatie": "1", "numar_zile": "3"},
                     "reteta": {"necesar": False}},
        })

    monkeypatch.setattr(consult, "generate", fake_generate)
    import server
    importlib.reload(server)
    from fastapi.testclient import TestClient
    return TestClient(server.app)


def wait_done(client, cid):
    for _ in range(100):
        c = client.get(f"/api/consultations/{cid}").json()
        if c["status"] in ("gata", "eroare"):
            return c
        time.sleep(0.05)
    raise AssertionError("not finished")


def test_text_consultation_saves_patient_and_acts(client):
    meta = client.post("/api/consultations", data={"transcript": "Medic: ... concediu trei zile."}).json()
    c = wait_done(client, meta["id"])
    assert c["status"] == "gata", c.get("error")
    keys = [d["key"] for d in c["documents"]]
    assert keys == ["fisa_consultatie", "concediu_medical"]  # only what was asked for

    patients = client.get("/api/patients?q=stefanescu").json()  # diacritics ignored
    assert len(patients) == 1 and patients[0]["cnp"] == "1800101400123"

    html = client.get(f"/api/consultations/{c['id']}/docs/concediu_medical").text
    assert "01 – Boală obișnuită" in html

    # A second visit with the same CNP lands in the same history.
    meta2 = client.post("/api/consultations", data={"transcript": "x"}).json()
    wait_done(client, meta2["id"])
    p = client.get(f"/api/patients/{patients[0]['id']}").json()
    assert len(p["visits"]) == 2


def test_rejects_empty_upload(client):
    assert client.post("/api/consultations", data={}).status_code == 400


def test_doctor_edits_survive_rerender_and_can_be_reverted(client):
    meta = client.post("/api/consultations", data={"transcript": "x"}).json()
    c = wait_done(client, meta["id"])
    url = f"/api/consultations/{c['id']}/docs/concediu_medical"
    generated = client.get(url).text

    edited = generated.replace("</body>", '<p>Corectat de medic</p><script>alert(1)</script></body>')
    edited = edited.replace("<body", '<body contenteditable="true" onclick="x()"', 1)
    saved = client.put(url, json={"html": edited}).json()
    assert next(d for d in saved["documents"] if d["key"] == "concediu_medical")["edited"]
    html = client.get(url).text
    assert "Corectat de medic" in html
    assert "<script" not in html and "onclick" not in html and "contenteditable" not in html

    # Correcting the patient's data re-renders documents, but never the edited one.
    pid = c["patient_id"]
    client.patch(f"/api/patients/{pid}", json={"adresa": "Str. Nouă 1"})
    assert "Corectat de medic" in client.get(url).text

    reverted = client.delete(f"{url}/edits").json()
    assert "edited" not in next(d for d in reverted["documents"] if d["key"] == "concediu_medical")
    assert "Corectat de medic" not in client.get(url).text

    assert client.put(f"/api/consultations/{c['id']}/docs/reteta", json={"html": "<p>x</p>"}).status_code == 404
    assert client.put(url, json={"html": ""}).status_code == 400


def test_document_pdf(client):
    pytest.importorskip("weasyprint")
    meta = client.post("/api/consultations", data={"transcript": "x"}).json()
    c = wait_done(client, meta["id"])
    r = client.get(f"/api/consultations/{c['id']}/docs/fisa_consultatie/pdf")
    assert r.status_code == 200, r.text
    assert r.content.startswith(b"%PDF")
    assert "fisa_consultatie_stefanescu-ion" in r.headers["content-disposition"]
