"""Shared settings. Every value can be overridden with an environment
variable (or a .env file in the project root)."""

import os
import platform
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = ROOT_DIR / "templates"
OUTPUTS_DIR = ROOT_DIR / "outputs"
DATA_DIR = ROOT_DIR / "data"

load_dotenv(ROOT_DIR / ".env")

# Whisper. CTranslate2 has no Metal/MPS backend, so on a Mac the model runs
# on the CPU; int8 is the fastest compute type there.
WHISPER_MODEL = os.getenv("LEXIMED_WHISPER_MODEL", "turbo")
WHISPER_DEVICE = os.getenv("LEXIMED_WHISPER_DEVICE", "cpu")
WHISPER_COMPUTE_TYPE = os.getenv("LEXIMED_WHISPER_COMPUTE_TYPE", "int8")
WHISPER_CPU_THREADS = int(os.getenv("LEXIMED_WHISPER_THREADS", "0"))  # 0 = auto

# Ollama
LLM_MODEL = os.getenv("LEXIMED_LLM_MODEL", "qwen3:8b")

IS_MAC = platform.system() == "Darwin"
