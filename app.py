import json
import streamlit as st
from pathlib import Path
from src.pipeline import run_pipeline

st.set_page_config(page_title="LexiMed", layout="wide")
st.title("LexiMed")

uploaded_file = st.file_uploader("Încarcă audio consultație", type=["wav", "mp3", "m4a"])

llm_model = st.selectbox(
    "Model Ollama",
    ["qwen3:8b", "gemma3:4b"],
    index=0
)

if uploaded_file is not None:
    Path("data/audio").mkdir(parents=True, exist_ok=True)
    save_path = Path("data/audio") / uploaded_file.name

    with open(save_path, "wb") as f:
        f.write(uploaded_file.read())

    st.success(f"Fișier salvat: {save_path}")

    if st.button("Rulează pipeline"):
        with st.spinner("Procesez..."):
            result = run_pipeline(str(save_path), llm_model=llm_model)

        st.subheader("Transcript")
        st.write(result["transcript"])

        st.subheader("JSON structurat")
        st.json(result["structured"])

        st.subheader("Fișă pacient")
        st.markdown(result["patient_sheet"])

        Path("outputs").mkdir(exist_ok=True)
        with open("outputs/structured.json", "w", encoding="utf-8") as f:
            json.dump(result["structured"], f, ensure_ascii=False, indent=2)