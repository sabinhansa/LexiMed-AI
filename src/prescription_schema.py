from typing import List, Optional
from pydantic import BaseModel, Field


class PrescribedDrug(BaseModel):
    cod_boala: str = ""
    tip_dg: str = ""
    denumire: str = ""
    ds: str = ""
    cantitate: str = ""
    procent: str = ""
    ua: str = ""


class AsiguratInfo(BaseModel):
    tip_asigurat: str = ""
    nume: str = ""
    prenume: str = ""
    cid: str = ""
    ce: str = ""
    pass_field: str = ""
    varsta: Optional[int] = None
    data_nasterii: str = ""
    sex: str = ""
    cetatenie: str = ""


class PrescriptionRomania(BaseModel):
    casa_asigurari: str = "CAS MB București"
    nr_decizie: str = ""
    asigurat: AsiguratInfo = Field(default_factory=AsiguratInfo)
    coduri_diagnostic: List[str] = Field(default_factory=list)
    data_prescriere: str = ""
    numar_zile_prescriere: str = ""
    medicamente: List[PrescribedDrug] = Field(default_factory=list)