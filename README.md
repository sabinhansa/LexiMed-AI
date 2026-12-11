# LexiMed-AI
## Generare cu Codex (macOS)

LexiMed generează fișa pacientului și rețeta prin [Codex CLI](https://developers.openai.com/codex/noninteractive)
(`codex exec --output-schema`), cu Ollama ca rezervă locală.

```bash
brew install codex        # sau: npm i -g @openai/codex
codex login               # contul ChatGPT/OpenAI de pe acest laptop
pip install -r requirements.txt
streamlit run app.py
```

- Motorul se alege din bara laterală (Codex + rezervă Ollama, doar Codex, doar Ollama) sau din linia de comandă:
  `python main.py text data/text/discutie1.txt --backend codex --codex-model gpt-5.5`.
- Variabile utile: `LEXIMED_LLM_BACKEND` (`auto`/`codex`/`ollama`), `LEXIMED_CODEX_MODEL`, `LEXIMED_CODEX_EFFORT`.
- Rulările Codex sunt `--ephemeral`, deci transcriptele pacienților nu rămân în `~/.codex/sessions`
  (`LEXIMED_CODEX_KEEP_SESSIONS=1` le păstrează).
- Panoul „Utilizare Codex” citește local `~/.codex/sessions` (limitele de 5 ore și săptămânale, tokeni pe zi)
  și `data/codex_usage.jsonl` (tokenii folosiți de LexiMed). Nimic nu este trimis în altă parte.
