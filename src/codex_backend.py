"""Structured generation through the Codex CLI (`codex exec --output-schema`).

Codex runs with the user's own ChatGPT/OpenAI login on this machine. Each call:
  * turns a Pydantic model into a strict JSON Schema (every key required,
    additionalProperties false, no $ref), which `--output-schema` expects;
  * pipes the prompt through stdin, reads the final JSON message from `-o`;
  * reads the token usage from the `turn.completed` event of `--json`;
  * appends that usage to a local log so the app can show it.

Runs are `--ephemeral` by default so patient transcripts are not kept in
Codex's session files on disk (set LEXIMED_CODEX_KEEP_SESSIONS=1 to keep them).
"""

from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Type, TypeVar

from pydantic import BaseModel

from src import config  # loads .env before the settings below are read

T = TypeVar("T", bound=BaseModel)

CODEX_BIN = os.environ.get("LEXIMED_CODEX_BIN", "codex")
DEFAULT_TIMEOUT_S = int(os.environ.get("LEXIMED_CODEX_TIMEOUT", "300"))
USAGE_LOG = Path(os.environ.get("LEXIMED_USAGE_LOG") or config.DATA_DIR / "codex_usage.jsonl")

# Keys that strict structured outputs do not accept, or that only add noise.
_DROP_KEYS = {"default", "title"}


class CodexError(RuntimeError):
    pass


@dataclass
class CodexUsage:
    input_tokens: int = 0
    cached_input_tokens: int = 0
    output_tokens: int = 0
    reasoning_output_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    def add(self, other: "CodexUsage") -> None:
        self.input_tokens += other.input_tokens
        self.cached_input_tokens += other.cached_input_tokens
        self.output_tokens += other.output_tokens
        self.reasoning_output_tokens += other.reasoning_output_tokens

    def to_dict(self) -> Dict[str, int]:
        return {
            "input_tokens": self.input_tokens,
            "cached_input_tokens": self.cached_input_tokens,
            "output_tokens": self.output_tokens,
            "reasoning_output_tokens": self.reasoning_output_tokens,
            "total_tokens": self.total_tokens,
        }


@dataclass
class CodexResult:
    data: Dict[str, Any]
    usage: CodexUsage = field(default_factory=CodexUsage)
    thread_id: str = ""
    seconds: float = 0.0


def codex_available() -> bool:
    return shutil.which(CODEX_BIN) is not None


# --------------------------------------------------------------------------- #
# Schema conversion
# --------------------------------------------------------------------------- #

def _resolve_ref(ref: str, defs: Dict[str, Any]) -> Dict[str, Any]:
    name = ref.rsplit("/", 1)[-1]
    if name not in defs:
        raise CodexError(f"Unknown schema reference: {ref}")
    return defs[name]


def _is_free_dict(node: Dict[str, Any]) -> bool:
    return node.get("type") == "object" and not node.get("properties")


_KV_ITEM = {
    "type": "object",
    "properties": {"key": {"type": "string"}, "value": {"type": "string"}},
    "required": ["key", "value"],
    "additionalProperties": False,
}


def _strictify(node: Any, defs: Dict[str, Any], path: Tuple[str, ...], free_dicts: List[Tuple[str, ...]]) -> Any:
    if isinstance(node, list):
        return [_strictify(n, defs, path, free_dicts) for n in node]
    if not isinstance(node, dict):
        return node

    if "$ref" in node:
        merged = {**copy.deepcopy(_resolve_ref(node["$ref"], defs)),
                  **{k: v for k, v in node.items() if k != "$ref"}}
        return _strictify(merged, defs, path, free_dicts)

    # A free-form dict (e.g. `vitals: dict`) can't be expressed in strict mode:
    # ask for a list of {key, value} pairs and fold it back afterwards.
    if _is_free_dict(node):
        free_dicts.append(path)
        out = {"type": "array", "items": copy.deepcopy(_KV_ITEM)}
        if "description" in node:
            out["description"] = node["description"]
        return out

    out: Dict[str, Any] = {}
    for key, value in node.items():
        if key in _DROP_KEYS or key == "$defs":
            continue
        if key == "properties":
            out[key] = {
                name: _strictify(sub, defs, path + (name,), free_dicts)
                for name, sub in value.items()
            }
        elif key == "items":
            out[key] = _strictify(value, defs, path + ("[]",), free_dicts)
        elif key in ("anyOf", "allOf", "oneOf"):
            out[key] = _strictify(value, defs, path, free_dicts)
        else:
            out[key] = value

    if out.get("type") == "object":
        out["required"] = list(out.get("properties", {}).keys())
        out["additionalProperties"] = False
    return out


def strict_schema(model: Type[BaseModel]) -> Tuple[Dict[str, Any], List[Tuple[str, ...]]]:
    """Return (strict schema, paths of free-form dicts that became key/value lists)."""
    raw = model.model_json_schema()
    defs = raw.get("$defs", {})
    free_dicts: List[Tuple[str, ...]] = []
    schema = _strictify(raw, defs, (), free_dicts)
    return schema, free_dicts


def _fold_free_dicts(data: Any, path: Tuple[str, ...]) -> None:
    if not path:
        return
    head, rest = path[0], path[1:]
    if head == "[]":
        if isinstance(data, list):
            for item in data:
                _fold_free_dicts(item, rest)
        return
    if not isinstance(data, dict) or head not in data:
        return
    if rest:
        _fold_free_dicts(data[head], rest)
        return
    value = data[head]
    if isinstance(value, list):
        data[head] = {
            str(p.get("key", "")).strip(): p.get("value", "")
            for p in value
            if isinstance(p, dict) and str(p.get("key", "")).strip()
        }


# --------------------------------------------------------------------------- #
# Running codex exec
# --------------------------------------------------------------------------- #

def _parse_events(stdout: str) -> Tuple[CodexUsage, str, List[str]]:
    usage = CodexUsage()
    thread_id = ""
    errors: List[str] = []
    for line in stdout.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        etype = event.get("type", "")
        if etype == "thread.started":
            thread_id = event.get("thread_id", "") or thread_id
        elif etype == "turn.completed":
            u = event.get("usage") or {}
            usage.add(CodexUsage(
                input_tokens=int(u.get("input_tokens", 0) or 0),
                cached_input_tokens=int(u.get("cached_input_tokens", 0) or 0),
                output_tokens=int(u.get("output_tokens", 0) or 0),
                reasoning_output_tokens=int(u.get("reasoning_output_tokens", 0) or 0),
            ))
        elif etype in ("turn.failed", "error"):
            err = event.get("error") or {}
            msg = err.get("message") if isinstance(err, dict) else None
            errors.append(msg or event.get("message") or json.dumps(event, ensure_ascii=False))
    return usage, thread_id, errors


def _log_usage(task: str, model: Optional[str], result: CodexResult) -> None:
    try:
        USAGE_LOG.parent.mkdir(parents=True, exist_ok=True)
        entry = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "task": task,
            "model": model or "",
            "seconds": round(result.seconds, 2),
            **result.usage.to_dict(),
        }
        with USAGE_LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass  # usage logging must never break generation


def run_codex_json(
    prompt: str,
    schema: Dict[str, Any],
    model: Optional[str] = None,
    reasoning_effort: Optional[str] = None,
    timeout: int = DEFAULT_TIMEOUT_S,
) -> CodexResult:
    if not codex_available():
        raise CodexError(
            f"Nu găsesc comanda '{CODEX_BIN}'. Instalează Codex CLI (npm i -g @openai/codex "
            "sau brew install codex) și rulează `codex login`."
        )

    with tempfile.TemporaryDirectory(prefix="leximed-codex-") as tmp:
        tmp_path = Path(tmp)
        schema_file = tmp_path / "schema.json"
        out_file = tmp_path / "out.json"
        schema_file.write_text(json.dumps(schema, ensure_ascii=False), encoding="utf-8")

        cmd = [
            CODEX_BIN, "exec",
            "--json",
            "--skip-git-repo-check",
            "--sandbox", "read-only",
            "--output-schema", str(schema_file),
            "-o", str(out_file),
            "-C", str(tmp_path),
        ]
        if os.environ.get("LEXIMED_CODEX_KEEP_SESSIONS") != "1":
            cmd.append("--ephemeral")
        if model:
            cmd += ["-m", model]
        if reasoning_effort:
            cmd += ["-c", f"model_reasoning_effort={reasoning_effort}"]
        cmd.append("-")  # read the prompt from stdin

        start = time.monotonic()
        try:
            proc = subprocess.run(
                cmd, input=prompt, capture_output=True, text=True,
                timeout=timeout, encoding="utf-8",
            )
        except subprocess.TimeoutExpired as e:
            raise CodexError(f"Codex nu a răspuns în {timeout}s") from e
        elapsed = time.monotonic() - start

        usage, thread_id, errors = _parse_events(proc.stdout)
        if proc.returncode != 0 or not out_file.exists():
            detail = "; ".join(errors) or proc.stderr.strip()[-800:] or f"exit {proc.returncode}"
            raise CodexError(f"codex exec a eșuat: {detail}")

        text = out_file.read_text(encoding="utf-8").strip()

    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise CodexError(f"Codex nu a returnat JSON valid: {text[:300]}") from e

    return CodexResult(data=data, usage=usage, thread_id=thread_id, seconds=elapsed)


def generate_structured(
    model_cls: Type[T],
    system_prompt: str,
    user_prompt: str,
    task: str,
    codex_model: Optional[str] = None,
    reasoning_effort: Optional[str] = None,
) -> Tuple[T, CodexUsage]:
    """Fill `model_cls` from the prompts with Codex. Returns (instance, usage)."""
    schema, free_dicts = strict_schema(model_cls)
    prompt = (
        f"{system_prompt.strip()}\n\n"
        "Nu rula comenzi și nu citi fișiere: răspunde doar cu obiectul JSON cerut de schemă.\n\n"
        f"{user_prompt.strip()}\n"
    )
    result = run_codex_json(prompt, schema, model=codex_model, reasoning_effort=reasoning_effort)
    for p in free_dicts:
        _fold_free_dicts(result.data, p)
    _log_usage(task, codex_model, result)
    return model_cls.model_validate(result.data), result.usage
