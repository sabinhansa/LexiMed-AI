#!/usr/bin/env bash
# LexiMed-AI helper for macOS (also works on Linux).
#
#   scripts/mac.sh setup            create/update the conda env, pull the LLM
#   scripts/mac.sh check            check that everything is installed
#   scripts/mac.sh app              start LexiMed (opens http://127.0.0.1:8000)
#   scripts/mac.sh dev              same, and the page reloads when web/ changes
#   scripts/mac.sh classic          the old Streamlit page
#   scripts/mac.sh cli <args...>    run main.py, e.g. cli text data/text/x.txt
#
# Settings (optional, also readable from .env):
#   LEXIMED_ENV=leximed            conda env name
#   LEXIMED_LLM_MODEL=qwen3:8b     Ollama model to pull and use
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_NAME="${LEXIMED_ENV:-leximed}"
LLM_MODEL="${LEXIMED_LLM_MODEL:-qwen3:8b}"
cd "$ROOT"

die() { echo "error: $*" >&2; exit 1; }

find_conda() {
  command -v conda >/dev/null 2>&1 && return 0
  for base in "$HOME/miniforge3" "$HOME/miniconda3" "$HOME/anaconda3" \
              /opt/homebrew/Caskroom/miniforge/base /opt/homebrew/Caskroom/miniconda/base \
              /usr/local/Caskroom/miniforge/base /usr/local/Caskroom/miniconda/base; do
    if [ -x "$base/bin/conda" ]; then export PATH="$base/bin:$PATH"; return 0; fi
  done
  die "conda not found. Install Miniforge: brew install --cask miniforge && conda init zsh"
}

env_prefix() {
  conda env list | awk -v n="$ENV_NAME" '$1==n {print $NF}'
}

# Make Pango/GObject (needed by WeasyPrint) findable by dlopen on macOS.
lib_paths() {
  local prefix="$1"
  export DYLD_FALLBACK_LIBRARY_PATH="$prefix/lib:/opt/homebrew/lib:/usr/local/lib:/usr/lib${DYLD_FALLBACK_LIBRARY_PATH:+:$DYLD_FALLBACK_LIBRARY_PATH}"
  export PATH="$prefix/bin:$PATH"
}

run_in_env() {
  find_conda
  local prefix; prefix="$(env_prefix)"
  [ -n "$prefix" ] || die "conda env '$ENV_NAME' missing. Run: scripts/mac.sh setup"
  lib_paths "$prefix"
  exec "$prefix/bin/python" "$@"
}

cmd_setup() {
  if [ "$(uname -s)" = "Darwin" ] && [ "$(uname -m)" = "x86_64" ] \
     && [ "$(sysctl -in sysctl.proc_translated 2>/dev/null || echo 0)" = "1" ]; then
    echo "warning: this shell runs under Rosetta. Use a native arm64 terminal" \
         "and arm64 Miniforge, or Whisper will be much slower." >&2
  fi
  find_conda
  if [ -n "$(env_prefix)" ]; then
    echo ">> Updating conda env '$ENV_NAME'"
    conda env update -n "$ENV_NAME" -f env.yml --prune
  else
    echo ">> Creating conda env '$ENV_NAME'"
    conda env create -n "$ENV_NAME" -f env.yml
  fi

  if command -v ollama >/dev/null 2>&1; then
    if ! curl -fsS "${OLLAMA_HOST:-http://127.0.0.1:11434}/api/tags" >/dev/null 2>&1; then
      echo ">> Starting Ollama in the background"
      (ollama serve >/tmp/ollama.log 2>&1 &) ; sleep 3
    fi
    echo ">> Pulling $LLM_MODEL (first time is a few GB)"
    ollama pull "$LLM_MODEL"
  else
    echo "!! Ollama not installed. Run: brew install ollama  (or get the app from ollama.com)," \
         "then: ollama pull $LLM_MODEL" >&2
  fi

  mkdir -p data/audio data/text outputs
  echo ">> Done. Next: scripts/mac.sh check, then scripts/mac.sh app"
}

case "${1:-}" in
  setup) cmd_setup ;;
  check) shift; run_in_env scripts/check_env.py "$@" ;;
  app)   shift; run_in_env server.py "$@" ;;
  dev)   shift; export LEXIMED_DEV=1; run_in_env server.py "$@" ;;
  classic) shift; find_conda; p="$(env_prefix)"; [ -n "$p" ] || die "run setup first"
         lib_paths "$p"; exec "$p/bin/python" -m streamlit run app.py "$@" ;;
  cli)   shift; run_in_env main.py "$@" ;;
  *) sed -n '2,12p' "$0"; exit 1 ;;
esac
