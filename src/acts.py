"""Render the documents of one consultation from Codex's record.

The consultation sheet is always made. Every other act is made only when the
doctor asked for it (its `necesar` flag). Fixed identifiers come from the
doctor profile and the patient record, never from the model.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List

from jinja2 import Environment, FileSystemLoader, select_autoescape

from src.config import TEMPLATES_DIR
from src.consult_schema import ConsultationRecord
from src.prescription_render import render_prescription_html
from src.prescription_schema import AsiguratInfo, PrescribedDrug, PrescriptionRomania

env = Environment(
    loader=FileSystemLoader(str(TEMPLATES_DIR)),
    autoescape=select_autoescape(["html", "j2"]),
)

# key, title shown in the app, title on the form, legal basis, short hint
ACTS: List[Dict[str, str]] = [
    {"key": "fisa_consultatie", "label": "Fișa consultației", "title": "FIȘA CONSULTAȚIEI",
     "basis": "", "hint": "Ce s-a spus, pe scurt"},
    {"key": "reteta", "label": "Rețetă", "title": "PRESCRIPȚIE MEDICALĂ",
     "basis": "", "hint": "Medicamente prescrise"},
    {"key": "trimitere_clinica", "label": "Bilet de trimitere", "title": "BILET DE TRIMITERE",
     "basis": "pentru servicii medicale clinice / internare · Ordin MS/CNAS 867/541/2011",
     "hint": "Către specialist sau internare"},
    {"key": "trimitere_paraclinica", "label": "Trimitere analize", "title": "BILET DE TRIMITERE",
     "basis": "pentru investigații medicale paraclinice · Ordin MS/CNAS 2168/502/2023",
     "hint": "Analize și investigații"},
    {"key": "concediu_medical", "label": "Concediu medical", "title": "CERTIFICAT DE CONCEDIU MEDICAL",
     "basis": "OUG 158/2005 · model Ordin MS/CNAS 1092/745/2020 · partea medicului",
     "hint": "Certificat de concediu"},
    {"key": "adeverinta_medicala", "label": "Adeverință medicală", "title": "ADEVERINȚĂ MEDICALĂ",
     "basis": "", "hint": "Pentru școală, serviciu, examen"},
    {"key": "scrisoare_medicala", "label": "Scrisoare medicală", "title": "SCRISOARE MEDICALĂ",
     "basis": "Anexa 43 · Ordin MS/CNAS 1857/441/2023", "hint": "Către medicul de familie"},
]
ACT_BY_KEY = {a["key"]: a for a in ACTS}

INDEMNITY_CODES = {
    "01": "Boală obișnuită", "02": "Accident în timpul deplasării la/de la locul de muncă",
    "03": "Accident de muncă", "04": "Boală profesională", "05": "Boală infectocontagioasă grupa A",
    "06": "Urgență medico-chirurgicală", "07": "Carantină", "08": "Sarcină și lăuzie",
    "09": "Îngrijire copil bolnav", "10": "Reducere cu 1/4 a duratei normale de lucru",
    "11": "Trecere temporară în altă muncă", "12": "Tuberculoză", "13": "Boală cardiovasculară",
    "14": "Neoplazii, SIDA", "15": "Risc maternal",
}

MONTHS = ["ianuarie", "februarie", "martie", "aprilie", "mai", "iunie", "iulie",
          "august", "septembrie", "octombrie", "noiembrie", "decembrie"]


def needed_acts(record: ConsultationRecord) -> List[str]:
    acts = record.acte
    keys = ["fisa_consultatie"]
    for key in ACT_BY_KEY:
        if key != "fisa_consultatie" and getattr(acts, key).necesar:
            keys.append(key)
    return keys


def _prescription(record: ConsultationRecord, patient: Dict[str, Any],
                  doctor: Dict[str, str], date: str) -> PrescriptionRomania:
    rx = record.acte.reteta
    age = patient.get("varsta", "")
    return PrescriptionRomania(
        casa_asigurari=doctor.get("casa_asigurari", ""),
        asigurat=AsiguratInfo(
            nume=patient.get("nume", ""), prenume=patient.get("prenume", ""),
            cid=patient.get("cnp", ""), sex=patient.get("sex", ""),
            data_nasterii=patient.get("data_nasterii", ""),
            varsta=int(age) if str(age).isdigit() else None,
        ),
        coduri_diagnostic=[c for c in {d.cod_boala for d in rx.medicamente} if c],
        data_prescriere=date,
        numar_zile_prescriere=rx.numar_zile,
        medicamente=[
            PrescribedDrug(
                cod_boala=d.cod_boala, denumire=d.denumire,
                ds=" ".join(x for x in (d.doza, d.frecventa, d.durata) if x),
                cantitate=d.cantitate,
            )
            for d in rx.medicamente
        ],
    )


def render_act(key: str, record: ConsultationRecord, patient: Dict[str, Any],
               doctor: Dict[str, str], when: datetime) -> str:
    date = when.strftime("%d.%m.%Y")
    if key == "reteta":
        return render_prescription_html(_prescription(record, patient, doctor, date))
    act = ACT_BY_KEY[key]
    name = " ".join(x for x in (patient.get("nume", ""), patient.get("prenume", "")) if x)
    code = record.acte.concediu_medical.cod_indemnizatie.strip().zfill(2) \
        if record.acte.concediu_medical.cod_indemnizatie.strip() else ""
    return env.get_template(f"acts/{key}.html.j2").render(
        title=act["title"], basis=act["basis"], r=record, p=patient,
        patient_name=name, doctor=doctor, date=date,
        month=f"{MONTHS[when.month - 1]} {when.year}",
        cod=code, cod_text=INDEMNITY_CODES.get(code, ""),
    )
