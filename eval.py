import re
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd
from datasets import load_dataset
from jiwer import wer
from faster_whisper import WhisperModel


def normalize_text(text: str) -> str:
    text = text.strip().lower()
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"[„”\"'`]", "", text)
    text = re.sub(r"[.,!?;:()$begin:math:display$$end:math:display${}\-]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


print("Loading FLEURS Romanian...")
ds = load_dataset(
    "google/fleurs",
    "ro_ro",
    split="test[:50]",
    trust_remote_code=True,
)

print("Loading faster-whisper model...")
model = WhisperModel("turbo", device="cpu", compute_type="int8")

refs = []
preds = []
rows = []

for i, sample in enumerate(ds, start=1):
    audio_array = sample["audio"]["array"]
    sampling_rate = sample["audio"]["sampling_rate"]
    reference = sample["transcription"]

    # faster-whisper accepts the audio waveform directly
    audio_array = np.asarray(audio_array, dtype=np.float32)

    segments, _ = model.transcribe(
        audio_array,
        language="ro",
        vad_filter=True,
        beam_size=5,
    )
    prediction = " ".join(seg.text.strip() for seg in segments).strip()

    ref_norm = normalize_text(reference)
    pred_norm = normalize_text(prediction)

    refs.append(ref_norm)
    preds.append(pred_norm)

    rows.append({
        "sampling_rate": sampling_rate,
        "reference": reference,
        "prediction": prediction,
        "reference_norm": ref_norm,
        "prediction_norm": pred_norm,
    })

    print(f"{i}/{len(ds)} done")

score = wer(refs, preds)
print(f"\nWER: {score:.4f}")

Path("outputs").mkdir(exist_ok=True)
pd.DataFrame(rows).to_csv("outputs/fleurs_ro_predictions.csv", index=False)

with open("outputs/fleurs_ro_metrics_medium.txt", "w", encoding="utf-8") as f:
    f.write(f"wer={score:.6f}\n")
    f.write(f"num_samples={len(rows)}\n")
    f.write("dataset=google/fleurs\n")
    f.write("config=ro_ro\n")
    f.write("model=turbo\n")