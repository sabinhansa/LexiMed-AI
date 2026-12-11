"""What Codex returns for one recorded consultation.

One call fills everything: a neutral summary, the patient's identity as said
aloud, what the doctor stated, and the fields of every act the doctor asked
for. Each act has a `necesar` flag that is true only when the doctor said to
issue it, so the app never produces paperwork nobody asked for.
"""

from typing import List

from pydantic import BaseModel, Field


class PatientIdentity(BaseModel):
    nume: str = Field("", description="Numele de familie, doar dacă a fost rostit")
    prenume: str = Field("", description="Prenumele, doar dacă a fost rostit")
    cnp: str = Field("", description="CNP-ul, doar cifrele, doar dacă a fost rostit")
    data_nasterii: str = Field("", description="Data nașterii ZZ.LL.AAAA, doar dacă a fost rostită")
    varsta: str = Field("", description="Vârsta, doar dacă a fost rostită")
    sex: str = Field("", description="M sau F, doar dacă reiese explicit")
    adresa: str = Field("", description="Domiciliul, doar dacă a fost rostit")


class Drug(BaseModel):
    denumire: str = ""
    doza: str = ""
    frecventa: str = ""
    durata: str = ""
    cantitate: str = ""
    cod_boala: str = Field("", description="Codul de boală doar dacă medicul l-a rostit")


class Prescription(BaseModel):
    necesar: bool = Field(False, description="true doar dacă medicul a prescris medicamente")
    medicamente: List[Drug] = Field(default_factory=list)
    numar_zile: str = ""


class ClinicReferral(BaseModel):
    necesar: bool = Field(False, description="true doar dacă medicul a spus că trimite pacientul la un specialist sau la internare")
    specialitate: str = ""
    internare: bool = False
    diagnostic_prezumtiv: str = Field("", description="Exact cum l-a formulat medicul")
    cod_diagnostic: str = Field("", description="Cod ICD-10 doar dacă a fost rostit")
    motiv: str = ""
    investigatii_tratamente_efectuate: str = ""


class ParaclinicReferral(BaseModel):
    necesar: bool = Field(False, description="true doar dacă medicul a cerut analize sau investigații")
    investigatii: List[str] = Field(default_factory=list)
    diagnostic: str = ""
    cod_diagnostic: str = ""
    urgenta: bool = False


class SickLeave(BaseModel):
    necesar: bool = Field(False, description="true doar dacă medicul a spus că acordă concediu medical")
    initial: bool = True
    cod_indemnizatie: str = Field("", description="01-15, doar dacă reiese clar; altfel gol")
    numar_zile: str = ""
    de_la: str = ""
    pana_la: str = ""
    diagnostic: str = ""
    cod_diagnostic: str = ""


class MedicalCertificate(BaseModel):
    necesar: bool = Field(False, description="true doar dacă s-a cerut o adeverință medicală")
    scop: str = Field("", description="Pentru ce i se eliberează, cum a fost spus")
    constatari: str = ""
    concluzie: str = Field("", description="Exact cum a formulat-o medicul")
    recomandari: str = ""


class MedicalLetter(BaseModel):
    necesar: bool = Field(False, description="true doar dacă medicul a spus că scrie o scrisoare medicală")
    motive_prezentare: str = ""
    diagnostic: str = ""
    cod_diagnostic: str = ""
    anamneza: str = ""
    examen_clinic: str = ""
    examene_laborator: str = ""
    examene_paraclinice: str = ""
    tratament_efectuat: str = ""
    tratament_recomandat: str = ""
    alte_informatii: str = ""


class Acts(BaseModel):
    reteta: Prescription = Field(default_factory=Prescription)
    trimitere_clinica: ClinicReferral = Field(default_factory=ClinicReferral)
    trimitere_paraclinica: ParaclinicReferral = Field(default_factory=ParaclinicReferral)
    concediu_medical: SickLeave = Field(default_factory=SickLeave)
    adeverinta_medicala: MedicalCertificate = Field(default_factory=MedicalCertificate)
    scrisoare_medicala: MedicalLetter = Field(default_factory=MedicalLetter)


class ConsultationRecord(BaseModel):
    rezumat: str = Field("", description="2-4 propoziții neutre: cine, de ce a venit, ce a spus medicul că face")
    pacient: PatientIdentity = Field(default_factory=PatientIdentity)
    relatat_de_pacient: List[str] = Field(default_factory=list, description="Acuze și istoric, cu vorbele pacientului")
    constatari_medic: List[str] = Field(default_factory=list, description="Ce a constatat medicul cu voce tare")
    diagnostic_medic: str = Field("", description="Diagnosticul exact cum l-a rostit medicul, sau gol")
    tratament: List[str] = Field(default_factory=list, description="Tratamentul cum l-a spus medicul")
    recomandari: List[str] = Field(default_factory=list, description="Recomandările medicului")
    control: str = Field("", description="Când revine, dacă s-a spus")
    acte: Acts = Field(default_factory=Acts)
    citate: List[str] = Field(default_factory=list, description="Fraze copiate exact din transcript care susțin actele")
