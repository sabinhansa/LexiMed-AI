from jinja2 import Environment, FileSystemLoader

from src.config import TEMPLATES_DIR
from src.prescription_schema import PrescriptionRomania

env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)))


def render_prescription_html(data: PrescriptionRomania) -> str:
    template = env.get_template("prescription_ro.html.j2")
    return template.render(**data.model_dump())
