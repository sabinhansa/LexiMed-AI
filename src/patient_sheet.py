from jinja2 import Environment, FileSystemLoader
from src.schemas import PatientVisit

env = Environment(loader=FileSystemLoader("templates"))


def render_patient_sheet(visit: PatientVisit) -> str:
    template = env.get_template("patient_sheet.md.j2")
    return template.render(**visit.model_dump())