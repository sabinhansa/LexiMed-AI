import json
import sys

from src import config
from src.pipeline import run_audio_pipeline, run_text_pipeline


def main():
    if len(sys.argv) < 3:
        print("Usage:")
        print("  python main.py audio data/audio/audio1.mp3 [model_name]")
        print("  python main.py text data/text/discutie1.txt [model_name]")
        sys.exit(1)

    mode = sys.argv[1]
    input_path = sys.argv[2]
    llm_model = sys.argv[3] if len(sys.argv) > 3 else config.LLM_MODEL

    if mode == "audio":
        result = run_audio_pipeline(input_path, llm_model=llm_model)
    elif mode == "text":
        result = run_text_pipeline(input_path, llm_model=llm_model)
    else:
        raise ValueError("Mode trebuie să fie 'audio' sau 'text'")

    out = config.OUTPUTS_DIR
    out.mkdir(exist_ok=True)

    (out / "transcript.txt").write_text(result["transcript"], encoding="utf-8")
    (out / "structured.json").write_text(
        json.dumps(result["structured"], ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out / "prescription.json").write_text(
        json.dumps(result["prescription"], ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out / "patient_sheet.md").write_text(result["patient_sheet"], encoding="utf-8")
    (out / "prescription.html").write_text(result["prescription_html"], encoding="utf-8")

    written = [
        "transcript.txt",
        "structured.json",
        "prescription.json",
        "patient_sheet.md",
        "prescription.html",
    ]

    from src.pdf_export import PdfExportUnavailable, html_to_pdf

    try:
        html_to_pdf(result["prescription_html"], str(out / "prescription.pdf"))
        written.append("prescription.pdf")
    except PdfExportUnavailable as exc:
        print(f"PDF skipped: {exc}")

    print("Done.")
    for name in written:
        print(f"- outputs/{name}")


if __name__ == "__main__":
    main()
