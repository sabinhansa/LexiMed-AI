"""Streamlit pieces for the Codex backend: model settings and laptop usage."""

from __future__ import annotations

from datetime import datetime, timezone

import streamlit as st

from src.codex_backend import codex_available
from src.codex_usage import load_codex_usage
from src.extract import LLMConfig

_BACKEND_LABELS = {
    "auto": "Codex, cu Ollama ca rezervă",
    "codex": "Doar Codex",
    "ollama": "Doar Ollama (local)",
}


def _fmt_tokens(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}k"
    return str(n)


def _fmt_reset(dt) -> str:
    if not dt:
        return ""
    delta = dt - datetime.now(timezone.utc)
    secs = int(delta.total_seconds())
    if secs <= 0:
        return "resetat"
    hours, rem = divmod(secs, 3600)
    if hours >= 24:
        return f"se resetează {dt.astimezone().strftime('%a %H:%M')}"
    return f"se resetează în {hours}h {rem // 60}m"


def llm_settings() -> LLMConfig:
    """Sidebar controls; returns a fresh LLMConfig for one pipeline run."""
    st.sidebar.subheader("Model AI")
    has_codex = codex_available()
    backend = st.sidebar.radio(
        "Motor de generare",
        list(_BACKEND_LABELS),
        format_func=_BACKEND_LABELS.get,
        index=0 if has_codex else 2,
    )
    cfg = LLMConfig(backend=backend)
    if backend != "ollama":
        if not has_codex:
            st.sidebar.warning("Codex CLI nu este instalat. Rulează `brew install codex` și `codex login`.")
        cfg.codex_model = st.sidebar.text_input(
            "Model Codex", value=cfg.codex_model or "",
            placeholder="implicit din ~/.codex/config.toml",
        ).strip() or None
        effort = st.sidebar.selectbox("Efort de raționament", ["implicit", "minimal", "low", "medium", "high"], index=2)
        cfg.codex_reasoning_effort = None if effort == "implicit" else effort
    if backend != "codex":
        cfg.ollama_model = st.sidebar.selectbox("Model Ollama", ["qwen3:8b", "gemma3:4b"], index=0)
    return cfg


@st.cache_data(ttl=30, show_spinner=False)
def _usage():
    return load_codex_usage(days=7)


def codex_usage_panel() -> None:
    st.sidebar.subheader("Utilizare Codex")
    if st.sidebar.button("Reîmprospătează", key="codex_usage_refresh"):
        _usage.clear()
    u = _usage()

    if not u.found:
        st.sidebar.caption(f"Nu am găsit {u.home}. Rulează Codex o dată pe acest laptop.")
    else:
        if u.limits:
            for w in u.limits:
                pct = w.current_percent
                st.sidebar.progress(pct / 100, text=f"{w.label}: {pct:.0f}% folosit · {_fmt_reset(w.resets_at)}")
            plan = f"Plan {u.plan_type} · " if u.plan_type else ""
            seen = u.limits_seen_at.astimezone().strftime("%d %b %H:%M") if u.limits_seen_at else ""
            st.sidebar.caption(f"{plan}date din ultima sesiune Codex ({seen})")
        else:
            st.sidebar.caption("Nicio limită raportată încă în sesiunile Codex.")

        c1, c2 = st.sidebar.columns(2)
        c1.metric("Tokeni azi", _fmt_tokens(u.tokens_since(1)))
        c2.metric("Tokeni 7 zile", _fmt_tokens(u.tokens_since(7)))
        st.sidebar.bar_chart(
            {d.day.strftime("%d.%m"): d.total_tokens for d in u.days},
            height=120,
        )

    if u.app_runs:
        st.sidebar.caption(
            f"LexiMed: {len(u.app_runs)} generări prin Codex, {_fmt_tokens(u.app_tokens)} tokeni "
            "(rulări efemere, nu apar în sesiunile de mai sus)."
        )


def show_run_usage(runs) -> None:
    if not runs:
        return
    with st.expander("Detalii generare"):
        for r in runs:
            line = f"**{r['task']}** · {r['backend']} · {r.get('model', '')}"
            if r.get("total_tokens"):
                line += f" · {_fmt_tokens(r['total_tokens'])} tokeni"
            st.markdown(line)
            if r.get("fallback_reason"):
                st.caption(f"Codex indisponibil, am folosit Ollama: {r['fallback_reason']}")
