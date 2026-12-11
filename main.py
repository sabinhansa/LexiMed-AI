import json
import sys

from src import config
from src.extract import BACKENDS, LLMConfig
from src.pipeline import run_audio_pipeline, run_text_pipeline


def _pop_option(args, name):
    if name in args:
        i = args.index(name)
        value = args[i + 1]
        del args[i:i + 2]
        return value
    return None


def main():
    args = sys.argv[1:]
    backend = _pop_option(args, "--backend")
    codex_model = _pop_option(args, "--codex-model")

    if len(args) < 2 or (backend and backend not in BACKENDS):
        print("Usage:")
        print("  python main.py audio data/audio/audio1.mp3 [ollama_model] [--backend auto|codex|ollama] [--codex-model M]")
        print("  python main.py text data/text/discutie1.txt [ollama_model] [--backend auto|codex|ollama] [--codex-model M]")
        sys.exit(1)

    mode = args[0]
    input_path = args[1]
    llm = LLMConfig()
    if backend:
        llm.backend = backend
    if codex_model:
        llm.codex_model = codex_model
    if len(args) > 2:
        llm.ollama_model = args[2]

    if mode == "audio":
        result = run_audio_pipeline(input_path, llm=llm)
    elif mode == "text":
        result = run_text_pipeline(input_path, llm=llm)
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

    for run in result["llm_runs"]:
        tokens = f", {run['total_tokens']} tokeni" if run.get("total_tokens") else ""
        note = f" (rezervă: {run['fallback_reason']})" if run.get("fallback_reason") else ""
        print(f"[{run['task']}] {run['backend']} / {run['model']}{tokens}{note}")

    print("Done.")
    for name in written:
        print(f"- outputs/{name}")


if __name__ == "__main__":
    main()