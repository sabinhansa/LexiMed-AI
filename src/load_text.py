from pathlib import Path

def load_transcript_text(file_path: str) -> str:
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Nu am găsit fișierul: {file_path}")

    return path.read_text(encoding="utf-8").strip()