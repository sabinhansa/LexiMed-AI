"""Read Codex usage from this laptop.

Two sources:
  * ~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl (or $CODEX_HOME/sessions):
    every Codex session on the machine (CLI, IDE extension, desktop app).
    Their `token_count` events carry cumulative token usage per session and
    the plan's rate limits (5-hour and weekly windows, % used, reset time).
  * data/codex_usage.jsonl: the tokens LexiMed itself spent through
    `codex exec` (written by src/codex_backend.py).

Everything is read locally; nothing is sent anywhere.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.codex_backend import USAGE_LOG


def codex_home() -> Path:
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")


@dataclass
class RateWindow:
    name: str
    used_percent: float
    window_minutes: Optional[int]
    resets_at: Optional[datetime]

    @property
    def current_percent(self) -> float:
        """The snapshot is from the last Codex session; once the window reset it is 0."""
        if self.resets_at and self.resets_at <= datetime.now(timezone.utc):
            return 0.0
        return max(0.0, min(100.0, self.used_percent))

    @property
    def label(self) -> str:
        m = self.window_minutes or 0
        if m == 300:
            return "Fereastră 5 ore"
        if m == 10080:
            return "Săptămânal"
        if m and m % 1440 == 0:
            return f"{m // 1440} zile"
        if m and m % 60 == 0:
            return f"{m // 60} ore"
        return self.name


@dataclass
class DayUsage:
    day: date
    input_tokens: int = 0
    cached_input_tokens: int = 0
    output_tokens: int = 0
    sessions: int = 0

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


@dataclass
class CodexUsageSummary:
    found: bool = False
    home: str = ""
    plan_type: str = ""
    limits: List[RateWindow] = field(default_factory=list)
    limits_seen_at: Optional[datetime] = None
    days: List[DayUsage] = field(default_factory=list)  # oldest -> newest
    app_runs: List[Dict[str, Any]] = field(default_factory=list)

    def tokens_since(self, days: int) -> int:
        cutoff = date.today() - timedelta(days=days - 1)
        return sum(d.total_tokens for d in self.days if d.day >= cutoff)

    @property
    def app_tokens(self) -> int:
        return sum(int(r.get("total_tokens", 0) or 0) for r in self.app_runs)


def _parse_ts(value: Any) -> Optional[datetime]:
    if not value:
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, tz=timezone.utc)
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _session_files(home: Path, days: int) -> List[Path]:
    root = home / "sessions"
    if not root.is_dir():
        return []
    files: List[Path] = []
    today = date.today()
    # Sessions can stay open past midnight, so look one extra day back.
    for i in range(days + 1):
        d = today - timedelta(days=i)
        day_dir = root / f"{d.year:04d}" / f"{d.month:02d}" / f"{d.day:02d}"
        if day_dir.is_dir():
            files.extend(day_dir.glob("rollout-*.jsonl"))
    return files


def _read_session(path: Path) -> Dict[str, Any]:
    """Final cumulative usage of one session, plus its latest rate-limit snapshot."""
    out: Dict[str, Any] = {"usage": None, "ts": None, "limits": None, "limits_ts": None}
    try:
        with path.open(encoding="utf-8", errors="replace") as f:
            for line in f:
                if '"token_count"' not in line:
                    continue
                try:
                    ev = json.loads(line)
                except json.JSONDecodeError:
                    continue
                payload = ev.get("payload") or {}
                if payload.get("type") != "token_count":
                    continue
                ts = _parse_ts(ev.get("timestamp"))
                info = payload.get("info") or {}
                total = info.get("total_token_usage")
                if total:
                    out["usage"], out["ts"] = total, ts
                if payload.get("rate_limits"):
                    out["limits"], out["limits_ts"] = payload["rate_limits"], ts
    except OSError:
        pass
    return out


def _limits_from(raw: Dict[str, Any]) -> List[RateWindow]:
    windows = []
    for name in ("primary", "secondary"):
        w = raw.get(name)
        if not isinstance(w, dict):
            continue
        resets_at = _parse_ts(w.get("resets_at"))
        if resets_at is None and w.get("resets_in_seconds") is not None:
            resets_at = datetime.now(timezone.utc) + timedelta(seconds=float(w["resets_in_seconds"]))
        windows.append(RateWindow(
            name=name,
            used_percent=float(w.get("used_percent") or 0.0),
            window_minutes=w.get("window_minutes"),
            resets_at=resets_at,
        ))
    return windows


def read_app_runs(limit: int = 200) -> List[Dict[str, Any]]:
    if not USAGE_LOG.exists():
        return []
    runs = []
    for line in USAGE_LOG.read_text(encoding="utf-8").splitlines()[-limit:]:
        try:
            runs.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return runs


def load_codex_usage(days: int = 7) -> CodexUsageSummary:
    home = codex_home()
    summary = CodexUsageSummary(found=home.is_dir(), home=str(home), app_runs=read_app_runs())

    by_day: Dict[date, DayUsage] = {}
    for i in range(days):
        d = date.today() - timedelta(days=i)
        by_day[d] = DayUsage(day=d)

    latest_limits, latest_ts = None, None
    for path in _session_files(home, days):
        s = _read_session(path)
        if s["usage"] and s["ts"]:
            d = s["ts"].astimezone().date()
            if d in by_day:
                u = s["usage"]
                bucket = by_day[d]
                bucket.input_tokens += int(u.get("input_tokens", 0) or 0)
                bucket.cached_input_tokens += int(u.get("cached_input_tokens", 0) or 0)
                bucket.output_tokens += int(u.get("output_tokens", 0) or 0)
                bucket.sessions += 1
        if s["limits"] and s["limits_ts"] and (latest_ts is None or s["limits_ts"] > latest_ts):
            latest_limits, latest_ts = s["limits"], s["limits_ts"]

    summary.days = sorted(by_day.values(), key=lambda d: d.day)
    if latest_limits:
        summary.limits = _limits_from(latest_limits)
        summary.limits_seen_at = latest_ts
        summary.plan_type = str(latest_limits.get("plan_type") or "")
    return summary
