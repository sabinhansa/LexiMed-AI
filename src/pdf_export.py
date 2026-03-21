from pathlib import Path
from weasyprint import HTML

def html_to_pdf(html_content: str, output_path: str):
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    HTML(string=html_content).write_pdf(output_path)