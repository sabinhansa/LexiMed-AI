import json
import sys
from pathlib import Path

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

    Path("outputs").mkdir(exist_ok=True)

    with open("outputs/transcript.txt", "w", encoding="utf-8") as f:
        f.write(result["transcript"])

    with open("outputs/structured.json", "w", encoding="utf-8") as f:
        json.dump(result["structured"], f, ensure_ascii=False, indent=2)

    with open("outputs/prescription.json", "w", encoding="utf-8") as f:
        json.dump(result["prescription"], f, ensure_ascii=False, indent=2)

    with open("outputs/patient_sheet.md", "w", encoding="utf-8") as f:
        f.write(result["patient_sheet"])

    with open("outputs/prescription.html", "w", encoding="utf-8") as f:
        f.write(result["prescription_html"])

    for run in result["llm_runs"]:
        tokens = f", {run['total_tokens']} tokeni" if run.get("total_tokens") else ""
        note = f" (rezervă: {run['fallback_reason']})" if run.get("fallback_reason") else ""
        print(f"[{run['task']}] {run['backend']} / {run['model']}{tokens}{note}")

    print("Done.")
    print("- outputs/transcript.txt")
    print("- outputs/structured.json")
    print("- outputs/prescription.json")
    print("- outputs/patient_sheet.md")
    print("- outputs/prescription.html")


if __name__ == "__main__":
    main()