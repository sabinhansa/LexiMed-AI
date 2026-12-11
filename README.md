# LexiMed-AI

LexiMed turns a recorded doctor–patient consultation (Romanian) into structured
paperwork: a transcript (faster-whisper), a patient sheet and a Romanian
prescription (extracted by Codex through `codex exec --output-schema`, with a
local Ollama model as fallback), rendered to Markdown,
HTML and PDF (WeasyPrint).

## Running on a Mac

Tested for macOS on Apple Silicon (M1–M4). Intel Macs work the same way, only
slower.

### 1. Install the tools (once)

You need [Homebrew](https://brew.sh). Then, in a normal (not Rosetta) Terminal:

```bash
brew install --cask miniforge   # conda, native arm64
conda init zsh                  # then close and reopen Terminal
brew install codex              # or: npm i -g @openai/codex
codex login                     # signs in with your ChatGPT/OpenAI account
brew install ollama             # fallback; or download the app from https://ollama.com
```

ffmpeg and Pango (the library WeasyPrint needs for PDFs) are installed inside
the conda environment, so you do not need to `brew install` them.

### 2. Get the code and set it up

```bash
git clone https://github.com/sabinhansa/LexiMed-AI.git
cd LexiMed-AI
git checkout sabin
scripts/mac.sh setup
```

`setup` creates the `leximed` conda env from `env.yml`, starts Ollama if it is
not running, and pulls the default LLM (`qwen3:8b`, about 5 GB).

### 3. Check the install

```bash
scripts/mac.sh check
```

Every line should say `ok`. The script tells you what to fix if one does not.

### 4. Run it

Web app (opens http://127.0.0.1:8000 in your browser):

```bash
scripts/mac.sh app
```

The first time, Safari or Chrome asks for the microphone: allow it for
`127.0.0.1`. Then:

1. Press the red button. Recording starts at once.
2. Talk with the patient as usual. Say the acts out loud as you give them
   ("vă dau rețetă", "vă trimit la cardiologie", "concediu medical 3 zile").
3. Press **Încheie consultația**. The recording is saved, transcribed with
   Whisper and sent to Codex, which writes down only what was said: a short
   neutral summary, the consultation sheet and every act you asked for. It
   never adds opinions, diagnoses or corrections; empty fields stay empty.
4. The patient is found by CNP or name, or created, and the consultation and
   its documents are saved in their history. Open any document and press
   **Tipărește** (or Cmd+P), or **PDF** to save a PDF in Downloads.
5. To correct or complete a document, press **Editează** and type straight on
   the form. Empty fields are shown in yellow; a click on a checkbox ticks it.
   **Salvează** (or Cmd+S) keeps your version, **Renunță** (or Esc) drops it.
   Edited documents are marked "modificat", are never overwritten when the
   patient's or cabinet's data changes, and **Revino la varianta generată**
   brings back what Codex wrote.

Fill in your cabinet details once under the gear icon: they go on every act.
The page is white by default; the moon button in the top bar switches to dark
mode and the choice is remembered.

To try the app before the first real consultation, load five sample patients
(full Romanian consultations, treatments and acts, not real people):
`python scripts/seed_demo.py` inside the `leximed` env. It refuses if patients
already exist; delete `data/` to start clean.

`scripts/mac.sh dev` does the same and reloads the page whenever a file in
`web/` changes, so you can watch interface edits live. The old Streamlit page
is still there as `scripts/mac.sh classic`.

### LexiMed.app (Dock icon)

```bash
scripts/mac.sh bundle            # writes ~/Applications/LexiMed.app
```

Open LexiMed from Launchpad or Finder, or drag it to the Dock. It starts the
server from this folder and opens the page; if LexiMed is already running it just
opens the page. Quit it from the Dock. Server output goes to
`~/Library/Logs/LexiMed.log`. Run `bundle` again if you move this folder.

The icon lives in `web/icons/app-icon.svg`. After changing it, rebuild the PNG and
`.icns` files with `node scripts/make_icons.cjs` (needs Node and Playwright).
The other icon ideas are in `docs/icons/concepts/`.

Command line:

```bash
scripts/mac.sh cli audio data/audio/consultatie.m4a
scripts/mac.sh cli text  data/text/discutie1.txt
scripts/mac.sh cli text  data/text/discutie1.txt gemma3:4b   # other model
```

Results are written to `outputs/`: `transcript.txt`, `structured.json`,
`prescription.json`, `patient_sheet.md`, `prescription.html` and
`prescription.pdf`.

The first audio run downloads the Whisper `turbo` model (about 1.6 GB) into
`~/.cache/huggingface`. Later runs reuse it.

### Prefer plain conda commands?

`scripts/mac.sh` is only a convenience. The equivalent by hand is:

```bash
conda env create -f env.yml
conda activate leximed
export DYLD_FALLBACK_LIBRARY_PATH="$CONDA_PREFIX/lib:/opt/homebrew/lib:/usr/local/lib:/usr/lib"
ollama pull qwen3:8b
python server.py                     # or: python main.py text <file>
```

The `DYLD_FALLBACK_LIBRARY_PATH` line is what lets WeasyPrint find Pango on
macOS. Without it everything works except the PDF export.

## Settings

Set these in your shell or in a `.env` file in the project root:

| Variable | Default | What it does |
| --- | --- | --- |
| `LEXIMED_LLM_BACKEND` | `auto` | `auto` (Codex, Ollama if Codex fails), `codex` or `ollama` |
| `LEXIMED_CODEX_MODEL` | from `~/.codex/config.toml` | Codex model, e.g. `gpt-5.5` |
| `LEXIMED_CODEX_EFFORT` | Codex default | Reasoning effort: `minimal`, `low`, `medium`, `high` |
| `LEXIMED_CODEX_KEEP_SESSIONS` | off | `1` keeps LexiMed's Codex runs in `~/.codex/sessions` (off: runs are `--ephemeral`, so transcripts are not stored there) |
| `LEXIMED_LLM_MODEL` | `qwen3:8b` | Ollama model for extraction (fallback) |
| `LEXIMED_WHISPER_MODEL` | `turbo` | Whisper size: `tiny`, `base`, `small`, `medium`, `large-v3`, `turbo` |
| `LEXIMED_WHISPER_DEVICE` | `cpu` | `cpu` on a Mac (see below); `cuda` on an NVIDIA machine |
| `LEXIMED_WHISPER_COMPUTE_TYPE` | `int8` | `int8` is fastest on a Mac CPU |
| `LEXIMED_WHISPER_THREADS` | all cores minus 2 | CPU threads for Whisper |
| `OLLAMA_HOST` | `http://127.0.0.1:11434` | Where Ollama is running |

The web app's sidebar has the same backend choice, plus a **Codex usage**
panel. It reads `~/.codex/sessions` on this Mac (or `$CODEX_HOME/sessions`):
your plan's 5-hour and weekly limits with reset times, and tokens per day
across every Codex session. It also counts the tokens LexiMed itself spent,
logged in `data/codex_usage.jsonl`. Nothing leaves the machine. On the
command line: `python main.py text data/text/discutie1.txt --backend codex
--codex-model gpt-5.5`.

faster-whisper runs on CTranslate2, which has no Metal (GPU) backend, so on a
Mac transcription always runs on the CPU. If it is too slow for you, try
`LEXIMED_WHISPER_MODEL=small` (faster, a little less accurate).

## Troubleshooting

- **"WeasyPrint could not import some external libraries"**: start the app
  with `scripts/mac.sh`, or export `DYLD_FALLBACK_LIBRARY_PATH` as shown above.
  If Pango is missing, run `conda install -n leximed -c conda-forge pango`.
- **"codex exec a eșuat" / falls back to Ollama**: run `codex login` (or
  `codex login status`), and check that you have not hit the limits shown in
  the sidebar.
- **Ollama connection error**: open the Ollama app (or run `ollama serve`) and
  check `ollama list` shows your model.
- **Very slow transcription / "Rosetta" warning**: your conda is the Intel
  build. Remove it and install Miniforge from a native Terminal; `python -c
  "import platform; print(platform.machine())"` should print `arm64`.
- **Env out of date after a `git pull`**: run `scripts/mac.sh setup` again; it
  updates the existing env.

## Evaluation

`eval.py` measures Whisper's word error rate on 50 Romanian FLEURS samples. It
needs the heavier packages in `requirements-eval.txt` (PyTorch, datasets,
jiwer):

```bash
conda activate leximed
pip install -r requirements-eval.txt
python eval.py
```

## Project layout

```
server.py               web app: API + web/ (the main UI)
web/                    the interface: index.html, app.css, app.js (no build step)
src/consult.py          one consultation: audio → transcript → Codex → documents
src/consult_schema.py   what Codex fills in one call (summary, patient, acts)
src/consult_prompts.py  the scribe prompt: only what was said, no opinions
src/acts.py             renders the Romanian acts from templates/acts/
src/store.py            patient history saved under data/ as JSON
app.py                  older Streamlit UI
main.py                 command-line entry point
eval.py                 Whisper WER benchmark
src/config.py           paths and settings (env vars / .env)
src/transcribe.py       faster-whisper wrapper (model cached between runs)
src/extract.py          backend choice (Codex first, Ollama fallback)
src/codex_backend.py    codex exec with strict schemas from the Pydantic models
src/codex_usage.py      Codex limits and token usage from ~/.codex/sessions
src/ui_codex.py         Streamlit sidebar: model settings and Codex usage
src/extract_ollama.py   Ollama extraction (fallback)
src/prompts.py          extraction prompts
src/pipeline.py         audio/text → transcript → structured data → documents
src/pdf_export.py       HTML → PDF with WeasyPrint
templates/              Jinja templates for the patient sheet and prescription
scripts/mac.sh          setup / check / app / cli helper
scripts/check_env.py    install health check
```
