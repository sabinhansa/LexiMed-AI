from jinja2 import Environment, FileSystemLoader

from src.config import TEMPLATES_DIR
from src.schemas import PatientVisit

env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)))


def render_patient_sheet(visit: PatientVisit) -> str:
    template = env.get_template("patient_sheet.md.j2")
    return template.render(**visit.model_dump())
