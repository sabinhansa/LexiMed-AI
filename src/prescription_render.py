from jinja2 import Environment, FileSystemLoader
from src.prescription_schema import PrescriptionRomania

env = Environment(loader=FileSystemLoader("templates"))

def render_prescription_html(data: PrescriptionRomania) -> str:
    template = env.get_template("prescription_ro.html.j2")
    return template.render(**data.model_dump())