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
