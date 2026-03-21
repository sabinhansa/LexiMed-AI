import json
import sys
from pathlib import Path

from src.pipeline import run_audio_pipeline, run_text_pipeline


def main():
    if len(sys.argv) < 3:
        print("Usage:")
        print("  python main.py audio data/audio/audio1.mp3 [model_name]")
        print("  python main.py text data/text/discutie1.txt [model_name]")
        sys.exit(1)

    mode = sys.argv[1]
    input_path = sys.argv[2]
    llm_model = sys.argv[3] if len(sys.argv) > 3 else "qwen3:8b"

    if mode == "audio":
        result = run_audio_pipeline(input_path, llm_model=llm_model)
    elif mode == "text":
        result = run_text_pipeline(input_path, llm_model=llm_model)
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

    print("Done.")
    print("- outputs/transcript.txt")
    print("- outputs/structured.json")
    print("- outputs/prescription.json")
    print("- outputs/patient_sheet.md")
    print("- outputs/prescription.html")


if __name__ == "__main__":
    main()