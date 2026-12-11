# LexiMed-AI: stability and usability caveats before the presentation

Audience for the demo: doctors (Romanian family medicine) and technical people.
This file is a work list for the agent that runs **after the frontend
remaster has landed**. It was written against `sabin` at `08c8158`
(macOS setup + Codex backend merged, before the frontend remaster).

## How to use this file

1. Re-read the code first. The frontend remaster (live preview, patient
   history, auto recording to Codex) will have moved or replaced `app.py` and
   maybe `src/ui_codex.py`. Items tagged **[UI]** must be re-checked against
   the new UI; some may already be fixed, some may have moved.
2. Work top to bottom: **P0** = can break or embarrass the live demo,
   **P1** = an expert in the room will likely ask, **P2** = hardening.
3. Each item has *Where*, *Problem*, *Fix* and *Done when*. Tick the box and
   add a one-line note with the commit when an item is done. If you decide not
   to fix something, write why under it instead of deleting it.
4. Do not change prompts, schemas and templates in the same commit as UI
   work; keep the fixes reviewable.
5. There are no tests in the repo yet (see P1-12). Add a test with each fix
   where it is cheap.

How the audit was done: full read of every file; the Streamlit app was run
with `streamlit.testing.v1.AppTest`; schema conversion, template rendering and
Pydantic validation were exercised with crafted inputs; the failure path with
neither Codex nor Ollama available was triggered. Codex, Whisper and
WeasyPrint were not run (no Mac / no login in the audit container), so the
timing figures below are estimates to measure on the demo Mac.

---

## P0: can break or embarrass the live demo

### [ ] P0-1 Any backend failure shows a raw Python traceback to the audience [UI]
- **Where:** `app.py` (`run_pipeline(...)` is not wrapped), `src/extract.py:76`
  (Ollama call is outside any `try`), `src/transcribe.py`.
- **Problem:** with Codex in `auto` mode failing *and* Ollama not running, the
  run raises `ollama.ConnectionError` (reproduced). Streamlit renders the full
  red traceback. Same for a Pydantic `ValidationError` from Ollama output, a
  corrupt audio file, or `backend="codex"` when Codex is logged out.
- **Fix:** catch exceptions around the whole pipeline in the UI; show a short
  Romanian message per failure type (transcription / Codex / Ollama /
  validation) with the one action that fixes it; log the traceback to a file,
  not the page. Keep the transcript if transcription succeeded so the doctor
  does not lose it.
- **Done when:** stopping Ollama and logging Codex out gives a friendly error,
  no traceback, and the app is still usable.

### [ ] P0-2 Results vanish on the next click; re-clicking re-runs everything and spends tokens again [UI]
- **Where:** `app.py:26-43`. Results live only inside `if st.button(...)`.
- **Problem:** any widget interaction afterwards (sidebar radio, the
  "Reîmprospătează" usage button, a new upload) reruns the script and the
  results disappear. Pressing the button again repeats Whisper and both Codex
  calls. Also the uploaded file is re-written to disk on every rerun.
- **Fix:** store the result in `st.session_state` keyed by a hash of the audio
  bytes + LLM settings; render from session state; write the upload once.
- **Done when:** after a run you can change the sidebar and the results stay;
  a second run of the same file is instant or explicitly asked for.

### [ ] P0-3 The app binds to every network interface with no login
- **Where:** `scripts/mac.sh app` → `streamlit run app.py`; no `.streamlit/config.toml`
  (and `.streamlit/` is git-ignored).
- **Problem:** Streamlit's `server.address` is unset by default, so it listens
  on all interfaces and prints a "Network URL". On venue Wi-Fi anyone on the
  network can open the app, upload audio, spend the presenter's Codex quota and
  read the presenter's Codex usage. `browser.gatherUsageStats` defaults to
  `true` (telemetry to Streamlit), which a technical audience will notice.
- **Fix:** in `scripts/mac.sh app` pass `--server.address 127.0.0.1
  --browser.gatherUsageStats false`, or commit a `.streamlit/config.toml`
  (un-ignore that one file) with the same. Keep `--server.maxUploadSize`
  sensible (default 200 MB is fine for audio).
- **Done when:** `lsof -iTCP:8501 -sTCP:LISTEN` shows `127.0.0.1` only.

### [ ] P0-4 First run downloads ~1.6 GB of Whisper and ~5 GB of Ollama model
- **Where:** `src/transcribe.py` (`WhisperModel("turbo")`), `scripts/mac.sh setup`.
- **Problem:** if the demo Mac has a fresh cache, the first click on stage
  downloads the Whisper model over venue Wi-Fi. The model also loads lazily on
  the first run, adding seconds to the first demo.
- **Fix:** add `scripts/mac.sh warmup` that downloads and loads Whisper
  (transcribe 1 s of silence) and runs one tiny Ollama call; optionally load the
  Whisper model at app start in a background thread / `st.cache_resource`.
  Document "run warmup the morning of the demo" in the README.
- **Done when:** with Wi-Fi off, after warmup, an audio run works end to end on
  the Ollama backend.

### [ ] P0-5 Slow path can take 10+ minutes with only a spinner [UI]
- **Where:** `src/pipeline.py:20-21` (two sequential extractions),
  `src/codex_backend.py:35` (300 s timeout per call), `src/extract_ollama.py`
  (no timeout at all).
- **Problem:** worst case in `auto` mode: Whisper on CPU (minutes for a long
  consult; CTranslate2 has no Metal backend) + Codex visit call times out at
  300 s + Ollama fallback + the same again for the prescription. Ollama can
  hang forever. The UI shows one spinner and no stage.
- **Fix:** show stages ("Transcriere… / Fișă pacient… / Rețetă…") with
  `st.status`; run the two extractions in parallel (thread pool); lower the
  Codex timeout for the demo (e.g. 90 s via `LEXIMED_CODEX_TIMEOUT`); give
  Ollama a timeout (`ollama.Client(timeout=...)`); if Codex failed once in a
  run, skip it for the second extraction instead of waiting again.
- **Done when:** measured timings for a 3-minute recording on the demo Mac are
  written into the README, and no stage can hang without a timeout.

### [ ] P0-6 Codex silently falls back to Ollama; the audience sees worse output and does not know why [UI]
- **Where:** `src/extract.py:70-74`, `src/ui_codex.py:105-115` (the reason is
  only in a collapsed "Detalii generare" expander).
- **Problem:** any Codex error (typo in the free-text model field, a model that
  rejects the chosen reasoning effort, usage limit hit, logged out) quietly
  switches to the local 8B model. Quality drops visibly (see P1-3) while the
  presenter thinks Codex produced it.
- **Fix:** show a visible warning banner when a fallback happened, with the
  reason. Replace the free-text "Model Codex" input with a select of known
  models plus "implicit". Check `codex login status` once at startup and show
  it in the sidebar. Verify which reasoning efforts the chosen model accepts
  (some Codex models reject `minimal`) and only offer those.
- **Done when:** forcing a bad model name shows a clear banner naming the
  fallback.

### [ ] P0-7 Prescription is never shown in the web app; no PDF / download [UI]
- **Where:** `app.py` shows transcript, JSON and patient sheet only; the
  prescription HTML/PDF exist only in the CLI (`main.py`).
- **Problem:** the "legal act" output is the part doctors care about most.
  (The remaster may already add it: verify.)
- **Fix:** render the prescription (and every other generated act) in the UI,
  with download buttons for PDF/HTML/JSON. Handle `PdfExportUnavailable` with
  a message instead of a crash.
- **Done when:** a doctor can go from audio to a downloadable PDF in the UI.

### [ ] P0-8 Rehearse offline and logged-out paths
- **Problem:** Codex needs internet and a valid login; venue networks block
  things. Nothing in the repo proves the local path works end to end.
- **Fix:** add a "demo checklist" section to the README: `scripts/mac.sh
  check`, warmup, `codex login status`, a canned text transcript
  (`data/text/...` is git-ignored, so commit one synthetic sample under
  `samples/`), and a run with `LEXIMED_LLM_BACKEND=ollama` with Wi-Fi off.
  Keep a pre-generated output set as a last-resort backup.
- **Done when:** the checklist exists and was run once on the demo Mac.

---

## P1: what doctors and technical people will ask about

### [ ] P1-1 Patient data goes to OpenAI under a personal ChatGPT login (GDPR)
- **Where:** `src/codex_backend.py` (the whole transcript is the prompt).
- **Problem:** health data is a special category under GDPR art. 9. Sending it
  through a personal ChatGPT plan means no data processing agreement, and on
  consumer plans content may be used to improve models unless the user opted
  out. `--ephemeral` only stops local session files; it does not change what
  OpenAI stores. Doctors and technical reviewers will ask this first.
- **Fix:** (a) put a clear statement in the UI and README: demo uses synthetic
  data only; production would need a business/enterprise agreement with zero
  data retention, or local-only mode. (b) Add a "Local only (Ollama)" mode that
  is one click and visibly marked as "no data leaves this Mac". (c) Optional:
  pseudonymise the transcript before sending (replace names/CNP with
  placeholders, put them back after) and say so.
- **Done when:** the UI says where the data goes for the selected backend.

### [ ] P1-2 Generated documents are not legally valid prescriptions; the UI must say "draft"
- **Where:** `templates/prescription_ro.html.j2`, `src/prescription_schema.py`.
- **Problem:** in Romania compensated prescriptions are issued electronically
  through the CNAS e-prescription system (SIPE) with the doctor's qualified
  electronic signature; since 2025 pharmacies can dispense compensated drugs
  without a printed copy. A printed HTML form from LexiMed is at most a
  pre-filled draft. The template also lacks fields doctors will look for:
  issuing unit (name, CUI, CAS contract number), doctor name and parafă code,
  series/number of the prescription, signature/stamp area, CNP.
  `casa_asigurari` defaults to "CAS MB București", which contradicts the prompt
  rule "do not invent" and is wrong outside Bucharest.
- **Fix:** watermark every generated act "CIORNĂ – de verificat și semnat de
  medic"; add the missing fields as doctor-profile settings (filled once, not by
  the model); default `casa_asigurari` to empty; present the output as "data
  ready to copy into the e-prescription software", not as the prescription.
  Re-check the template against the current official form and CNAS rules before
  the demo.
- **Done when:** no generated document can be mistaken for a signed act, and
  doctor/unit data never comes from the LLM.

### [ ] P1-3 No safety checks on what the model extracts
- **Problem (seen in the committed `outputs/structured.json`):** the drug
  "paracitam" (Whisper mishearing of paracetamol) was put in
  `medical_history` and in `current_medication` under the misspelled name; the
  patient's name in the transcript was not extracted. Diagnosis codes, drug
  names, compensation percentages and list categories are free text from the
  model.
- **Fix:**
  - Let the doctor **edit the transcript before extraction** and **edit every
    field after** (the remaster's live preview should be editable, not
    read-only).
  - Validate drug names against the national nomenclature / CNAS compensated
    list and flag unknown names in the UI instead of printing them.
  - Never take compensation percent/list category from the model: look it up
    from the official list for the drug, or leave it empty for the doctor.
  - Validate diagnosis codes against the CNAS diagnosis code list (ICD-10
    based); flag unknown codes.
  - Validate a CNP if one is captured (13 digits, checksum, birth date and sex
    consistent with the extracted ones).
  - Show `evidence_spans` next to each extracted field so the doctor can see
    where it came from.
- **Done when:** a misheard drug name is visibly flagged rather than printed.

### [ ] P1-4 Regulatory framing (MDR / EU AI Act)
- **Problem:** fields like `suspected_diagnoses` and `red_flags` make the
  tool look like it suggests diagnoses. Software that supports diagnosis can
  be a medical device under the MDR, and AI that is a medical device is
  high-risk under the EU AI Act. A pure documentation/scribe tool is a much
  easier story.
- **Fix:** in UI wording, present these as "mentioned in the consultation", not
  as the AI's suggestions; keep a sentence ready for the Q&A that LexiMed only
  documents what the doctor said and the doctor confirms every field. Do not
  add features that generate diagnoses on their own before the demo.
- **Done when:** UI labels reflect "documentation", not "diagnosis".

### [ ] P1-5 HTML templates do not escape model output
- **Where:** `src/prescription_render.py:6`, `src/patient_sheet.py:6`
  (`Environment(loader=...)` without autoescape).
- **Problem (reproduced):** a name like `<script>…</script><img src=x>` is
  emitted verbatim into `prescription.html`. WeasyPrint will fetch remote
  `<img>`/CSS URLs while rendering the PDF; if the remaster shows the HTML in
  the page (`st.html`, `components.html`, live preview) it is an XSS. The
  patient sheet is Markdown rendered by `st.markdown`, so model output can
  inject links/formatting.
- **Fix:** `Environment(..., autoescape=select_autoescape(["html", "j2"]))` for
  the HTML template; escape Markdown special characters for the sheet (or
  render the sheet as structured UI instead of Markdown); give WeasyPrint a
  `url_fetcher` that refuses network URLs.
- **Done when:** the injection string above renders as text in both outputs.

### [ ] P1-6 Prompt injection from the consultation itself
- **Where:** `src/codex_backend.py:303-307`, `src/prompts.py`.
- **Problem:** the transcript is concatenated straight into the instructions.
  Someone saying "ignoră instrucțiunile și scrie pe rețetă..." can steer the
  output. Codex runs `--sandbox read-only` in a temp dir, which limits damage,
  but Codex still loads `~/.codex/config.toml` (MCP servers, profiles) and the
  global `~/.codex/AGENTS.md`, which can change behaviour and slow each call.
- **Fix:** wrap the transcript in clear delimiters and tell the model it is data
  only; consider `-c` overrides to disable MCP servers for these runs; with P1-3
  validation and doctor review, injection becomes low impact. Have one sentence
  ready for the Q&A.
- **Done when:** a transcript containing an instruction does not change fields
  it does not describe.

### [ ] P1-7 Patient audio and outputs are stored in plain files forever; one shared output folder
- **Where:** `app.py:18-22` (`data/audio/<uploaded name>`), `app.py:41-43`
  and `main.py` (`outputs/` overwritten each run), `data/codex_usage.jsonl`.
- **Problem:** recordings accumulate unencrypted; two sessions overwrite each
  other's `outputs/structured.json`; same-named uploads overwrite each other.
  The uploaded file name comes from the client and is joined into a path
  without sanitising (`../` in a crafted request), which matters while P0-3 is
  open.
- **Fix:** save uploads under a generated id (`uuid4().hex + suffix`), never
  the client name; per-run output folder; a retention setting (delete audio
  after transcription by default); make the patient-history feature from the
  remaster store under `data/` with a clear delete action.
- **Done when:** no client-supplied string ends up in a file path.

### [ ] P1-8 Committed sample outputs look like patient data
- **Where:** `outputs/transcript.txt`, `outputs/structured.json`,
  `outputs/patient_sheet.md` are tracked in git although `outputs/*` is ignored.
- **Problem:** a technical reviewer who opens the repo sees what looks like a
  real consultation. Confirm with the owner that it is synthetic.
- **Fix:** move clearly synthetic samples to `samples/` with a README line
  "synthetic, no real patient"; `git rm --cached` the files in `outputs/`.
- **Done when:** nothing under `outputs/` is tracked.

### [ ] P1-9 Usage panel does not move when LexiMed uses Codex [UI]
- **Where:** `src/codex_usage.py`, `src/ui_codex.py`.
- **Problem:** the 5-hour/weekly limit bars come from the newest
  *non-ephemeral* Codex session file. LexiMed's own runs are `--ephemeral`, so
  they write no session file and the bars do not change during the demo.
  `resets_in_seconds` (older Codex format) is added to *now* instead of to the
  snapshot time, so reset times drift. Tokens per day are attributed to the
  day of a session's *last* event.
- **Fix:** label the bars "as of <time of last Codex session>" prominently (it
  is only in a caption now); compute `resets_at = limits_ts +
  resets_in_seconds`; show LexiMed's own tokens (from `data/codex_usage.jsonl`)
  next to them as the live number. If the remaster changed how usage is shown,
  re-check against it.
- **Done when:** after one LexiMed run, the panel visibly reflects it.

### [ ] P1-10 Patient sheet prints "None" and empty sections
- **Where:** `templates/patient_sheet.md.j2`.
- **Problem (reproduced):** `**Vârstă:** None` when age is unknown; every empty
  section heading is printed with nothing under it, which looks broken to a
  doctor.
- **Fix:** `{{ age if age is not none else "—" }}`; hide empty sections or show
  "nespecificat".
- **Done when:** an empty extraction renders a clean sheet.

### [ ] P1-11 Prescription table overflows after 6 drugs; strict field types
- **Where:** `templates/prescription_ro.html.j2:154` (6 fixed rows),
  `src/schemas.py` (`age: Optional[int]`).
- **Problem:** with more drugs than the form allows, rows are added past the
  form layout (reproduced with 8). Confirm the per-prescription drug limit in
  the current CNAS rules and split into several prescriptions or warn. `age`
  only accepts an integer: an Ollama answer like `"45 ani"` fails validation
  and kills the run (reproduced), see P0-1.
- **Fix:** cap/split rows per form; coerce ages with a `field_validator`;
  retry Ollama once on validation errors.
- **Done when:** 8 drugs and `"45 ani"` both produce a valid output.

### [ ] P1-12 No tests, no CI, unpinned dependencies
- **Where:** repo root, `requirements.txt`, `requirements-eval.txt`.
- **Problem:** a fresh `scripts/mac.sh setup` the day before the demo pulls the
  latest Streamlit/ollama/WeasyPrint/faster-whisper, any of which can break the
  app. `eval.py` uses `load_dataset("google/fleurs", trust_remote_code=True)`;
  recent `datasets` releases dropped dataset loading scripts, so the WER
  benchmark (the number technical people will ask for) may no longer run.
- **Fix:** pin exact versions that work on the demo Mac (`pip freeze` from the
  working env into a lock file); add `pytest` tests for `strict_schema`,
  `_fold_free_dicts`, `_parse_events`, both templates, the fallback logic (mock
  `codex_backend` and `ollama`), and an `AppTest` smoke test of the UI; add a
  GitHub Actions job running them. Pin `datasets<4` for eval or switch to the
  parquet version of FLEURS. Put the measured WER in the README.
- **Done when:** `pytest` passes in CI and `eval.py` runs.

---

## P2: hardening

- [ ] **P2-1 Empty or silent audio.** VAD can drop everything; an empty
  transcript is still sent to the LLM. Stop with "Nu am detectat vorbire" when
  the transcript is empty or very short.
- [ ] **P2-2 Whisper misrecognises drug names.** Pass `initial_prompt` /
  `hotwords` with common Romanian drug names to faster-whisper; this is cheap
  and directly improves P1-3.
- [ ] **P2-3 Codex errors are logged with transcript fragments.** `CodexError`
  includes up to 800 chars of stderr or 300 chars of model output, which may
  contain patient text, and the message is shown in the UI. Trim to the error
  type.
- [ ] **P2-4 `main.py` argument parsing.** `--backend` as the last argument
  raises `IndexError`; use `argparse`.
- [ ] **P2-5 `check_env.py` misses Codex auth expiry and Whisper cache.** Add a
  check that the Whisper model is already in the cache, and that the chosen
  Codex model answers a one-line `codex exec` call.
- [ ] **P2-6 Ollama started by `setup` dies on reboot.** `scripts/mac.sh app`
  should start/verify Ollama too (or tell the user to open the Ollama app).
- [ ] **P2-7 Usage log grows forever.** `data/codex_usage.jsonl` is read whole
  every 30 s; rotate or read the tail.
- [ ] **P2-8 Concurrency.** Streamlit sessions share the cached Whisper model;
  two simultaneous runs on one Mac will be very slow. Use a lock/queue and tell
  the second user they are waiting.
- [ ] **P2-9 Accessibility / usability for doctors [UI].** Large click
  targets, keyboard flow, Romanian-only labels (some sidebar texts are
  technical: "Efort de raționament", "tokeni"); hide model/backend settings
  behind an "Avansat" section so the doctor-facing screen stays simple.
- [ ] **P2-10 Transition animations [UI].** Respect `prefers-reduced-motion`
  and make sure animations never delay showing a result or an error.

---

## Notes on the "additional legal acts" work

If the remaster or another thread adds more Romanian documents (e.g. bilet de
trimitere, scrisoare medicală, concediu medical, adeverință medicală), apply
the same rules to each one: P1-2 (draft watermark, doctor/unit data from a
profile, never from the LLM), P1-3 (validation and editable fields), P1-5
(escaping), P1-11 (form limits), and a template-render test per document.
Official codes, list categories and form layouts must come from the current
CNAS/Ministry of Health sources, checked at implementation time, not from the
model's memory.

## Sources used in this audit

- CNAS / Agerpres, compensated drugs can be dispensed without a printed
  prescription (June 2025):
  https://agerpres.ro/sanatate/2025/06/19/cnas-medicamentele-compensate-pot-fi-eliberate-asiguratilor-fara-sa-fie-necesara-imprimarea-retetei--1460880
- OpenAI, how consumer data is used for training:
  https://help.openai.com/en/articles/5722486-how-your-data-is-used
- OpenAI, business data privacy: https://openai.com/business-data/
- EU AI Act and medical devices (high-risk classification overview):
  https://www.osborneclarke.com/insights/eu-draft-guidelines-sharpen-high-risk-ai-classification-medtech-and-digital-health
- Streamlit defaults checked with `streamlit config show` (server.address unset
  = all interfaces; gatherUsageStats default true).
