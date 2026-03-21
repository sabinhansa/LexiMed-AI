from typing import List, Optional
from pydantic import BaseModel, Field


class Medication(BaseModel):
    name: str = ""
    dose: str = ""
    frequency: str = ""
    duration: str = ""


class Referral(BaseModel):
    specialty: str = ""
    reason: str = ""


class PatientVisit(BaseModel):
    patient_name: str = ""
    age: Optional[int] = None
    sex: str = ""
    chief_complaint: str = ""
    symptoms: List[str] = Field(default_factory=list)
    duration: str = ""
    medical_history: List[str] = Field(default_factory=list)
    current_medication: List[Medication] = Field(default_factory=list)
    allergies: List[str] = Field(default_factory=list)
    vitals: dict = Field(default_factory=dict)
    suspected_diagnoses: List[str] = Field(default_factory=list)
    investigations: List[str] = Field(default_factory=list)
    referral: Referral = Field(default_factory=Referral)
    follow_up: str = ""
    red_flags: List[str] = Field(default_factory=list)
    evidence_spans: List[str] = Field(default_factory=list)