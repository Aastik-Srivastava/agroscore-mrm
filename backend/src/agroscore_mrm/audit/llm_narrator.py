"""Optional LLM qualitative narrator (disabled by default via ENABLE_LLM_NARRATOR=false)."""

from __future__ import annotations

import os

import httpx


async def generate_qualitative_commentary(
    *,
    scenario_label: str,
    verdict: str,
    max_psi: float,
    inversion_warning: bool,
) -> str | None:
    """Return a 3-sentence qualitative commentary if ENABLE_LLM_NARRATOR=true, else None."""
    if os.getenv("ENABLE_LLM_NARRATOR", "false").strip().lower() != "true":
        return None

    ollama_url = os.getenv("OLLAMA_BASE_URL", "").strip()
    if not ollama_url:
        return None

    prompt = (
        f"In exactly 3 concise sentences, summarize model risk governance implications for "
        f"scenario '{scenario_label}' with verdict '{verdict}', max PSI {max_psi:.2f}, "
        f"and inversion_warning={inversion_warning}. Do not invent numbers."
    )
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(
                f"{ollama_url.rstrip('/')}/api/generate",
                json={
                    "model": os.getenv("OLLAMA_MODEL", "llama3.2"),
                    "prompt": prompt,
                    "stream": False,
                },
            )
            resp.raise_for_status()
            text = str(resp.json().get("response", "")).strip()
            return text or None
    except (httpx.HTTPError, ValueError, OSError):
        return None
