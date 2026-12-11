#!/usr/bin/env bash
# LexiMed-AI helper for macOS (also works on Linux).
#
#   scripts/mac.sh setup            create/update the conda env, pull the LLM
#   scripts/mac.sh check            check that everything is installed
#   scripts/mac.sh app              start LexiMed (opens http://127.0.0.1:8000)
#   scripts/mac.sh window           start LexiMed in its own window (no browser)
#   scripts/mac.sh dev              same, and the page reloads when web/ changes
#   scripts/mac.sh classic          the old Streamlit page
#   scripts/mac.sh bundle [dir]     make LexiMed.app (default ~/Applications) to start from Dock/Launchpad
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

# A double-clickable LexiMed.app with the app icon. It opens LexiMed in its own
# window (desktop.py) and starts the server from this checkout if needed.
# Closing the window or Cmd+Q quits.
cmd_bundle() {
  local dest="${1:-$HOME/Applications}"
  local app="$dest/LexiMed.app"
  local port="${LEXIMED_PORT:-8000}"
  echo ">> Building $app"
  rm -rf "$app"
  mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
  cp "$ROOT/assets/macos/LexiMed.icns" "$app/Contents/Resources/LexiMed.icns"
  cat > "$app/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>LexiMed</string>
  <key>CFBundleDisplayName</key><string>LexiMed</string>
  <key>CFBundleIdentifier</key><string>local.leximed.app</string>
  <key>CFBundleVersion</key><string>1.0</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleExecutable</key><string>LexiMed</string>
  <key>CFBundleIconFile</key><string>LexiMed</string>
  <key>LSMinimumSystemVersion</key><string>11.0</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSMicrophoneUsageDescription</key><string>LexiMed records the consultation.</string>
</dict></plist>
PLIST
  cat > "$app/Contents/MacOS/LexiMed" <<LAUNCH
#!/bin/bash
# Started from Finder the PATH is bare: add Homebrew so Ollama and conda are found.
export PATH="/opt/homebrew/bin:/usr/local/bin:\$PATH"
# Codex CLI installed with npm under nvm: add the newest Node's bin folder.
for d in \$(ls -d "\$HOME"/.nvm/versions/node/*/bin 2>/dev/null | sort -V); do PATH="\$d:\$PATH"; done
[ -d "\$HOME/.npm-global/bin" ] && PATH="\$HOME/.npm-global/bin:\$PATH"
export PATH
export LEXIMED_PORT="$port"
mkdir -p "\$HOME/Library/Logs"
exec "$ROOT/scripts/mac.sh" window >> "\$HOME/Library/Logs/LexiMed.log" 2>&1
LAUNCH
  chmod +x "$app/Contents/MacOS/LexiMed"
  # macOS only asks for folder access (Documents, Desktop, microphone) on behalf of
  # a real, signed binary, not a shell script: compile a tiny launcher when we can.
  if xcrun -f clang >/dev/null 2>&1; then
    mv "$app/Contents/MacOS/LexiMed" "$app/Contents/Resources/launch.sh"
    local src; src="$(mktemp -t leximed).c"
    cat > "$src" <<'CSRC'
#include <unistd.h>
#include <mach-o/dyld.h>
#include <libgen.h>
#include <stdio.h>
int main(void) {
  char exe[4096], script[4200]; uint32_t n = sizeof exe;
  if (_NSGetExecutablePath(exe, &n) != 0) return 1;
  snprintf(script, sizeof script, "%s/../Resources/launch.sh", dirname(exe));
  execl("/bin/bash", "bash", script, (char *)0);
  perror("LexiMed"); return 1;
}
CSRC
    xcrun clang -O2 -o "$app/Contents/MacOS/LexiMed" "$src" && rm -f "$src"
  fi
  xattr -cr "$app" 2>/dev/null || true
  codesign --force --deep -s - "$app" >/dev/null 2>&1 || true
  touch "$app"
  echo ">> Done. Open it from Launchpad or Finder, or drag it to the Dock. Log: ~/Library/Logs/LexiMed.log"
}

case "${1:-}" in
  setup) cmd_setup ;;
  check) shift; run_in_env scripts/check_env.py "$@" ;;
  app)   shift; run_in_env server.py "$@" ;;
  window) shift; run_in_env desktop.py "$@" ;;
  dev)   shift; export LEXIMED_DEV=1; run_in_env server.py "$@" ;;
  classic) shift; find_conda; p="$(env_prefix)"; [ -n "$p" ] || die "run setup first"
         lib_paths "$p"; exec "$p/bin/python" -m streamlit run app.py "$@" ;;
  cli)   shift; run_in_env main.py "$@" ;;
  bundle) shift; cmd_bundle "$@" ;;
  *) sed -n '2,14p' "$0"; exit 1 ;;
esac
