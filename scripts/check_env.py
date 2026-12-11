"""Quick health check for a LexiMed-AI install. Run via: scripts/mac.sh check"""

import platform
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

OK, BAD, WARN = "ok  ", "FAIL", "warn"
failures = 0


def report(status: str, name: str, detail: str = "") -> None:
    global failures
    if status == BAD:
        failures += 1
    print(f"[{status}] {name}{': ' + detail if detail else ''}")


def main() -> int:
    from src import config

    machine = platform.machine()
    report(OK, "platform", f"{platform.system()} {machine}, Python {platform.python_version()}")
    if config.IS_MAC and machine != "arm64" and "arm64" in platform.version().lower():
        report(WARN, "architecture", "x86_64 Python on Apple Silicon (Rosetta); install arm64 Miniforge")

    for mod in ["fastapi", "uvicorn", "multipart", "streamlit", "faster_whisper", "ctranslate2", "ollama", "pydantic", "jinja2"]:
        try:
            m = __import__(mod)
            report(OK, mod, getattr(m, "__version__", ""))
        except Exception as exc:  # noqa: BLE001
            report(BAD, mod, str(exc))

    report(OK if shutil.which("ffmpeg") else WARN, "ffmpeg",
           shutil.which("ffmpeg") or "not on PATH (only needed for unusual audio formats)")

    try:
        from src.pdf_export import html_to_pdf

        tmp = config.OUTPUTS_DIR / "_check.pdf"
        html_to_pdf("<p>Rețetă test ăîșțâ</p>", str(tmp))
        tmp.unlink(missing_ok=True)
        report(OK, "weasyprint", "PDF rendering works")
    except Exception as exc:  # noqa: BLE001
        report(BAD, "weasyprint", str(exc).splitlines()[0])

    codex = shutil.which("codex")
    if not codex:
        report(WARN, "codex", "not installed (brew install codex, then codex login); Ollama will be used")
    else:
        import subprocess

        try:
            st = subprocess.run([codex, "login", "status"], capture_output=True, text=True, timeout=20)
            out = (st.stdout + st.stderr).strip().splitlines()
            report(OK if st.returncode == 0 else WARN, "codex",
                   (out[-1] if out else "") if st.returncode == 0 else "not logged in: run `codex login`")
        except Exception as exc:  # noqa: BLE001
            report(WARN, "codex", f"could not check login ({exc.__class__.__name__})")

    try:
        import ollama

        names = [m.model for m in ollama.list().models]
        if any(n == config.LLM_MODEL or n.split(":")[0] == config.LLM_MODEL for n in names):
            report(OK, "ollama", f"server up, {config.LLM_MODEL} pulled")
        else:
            report(BAD, "ollama", f"server up but {config.LLM_MODEL} missing: ollama pull {config.LLM_MODEL}")
    except Exception as exc:  # noqa: BLE001
        report(BAD, "ollama", f"server not reachable ({exc.__class__.__name__}); open the Ollama app or run `ollama serve`")

    print()
    print("All good." if failures == 0 else f"{failures} problem(s) found.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
