"""Serper web search tool used by Groq."""

from __future__ import annotations

from typing import Any

import requests

from backend.app.core.config import require_env

SERPER_URL = "https://google.serper.dev/search"


def web_search(query: str, num: int = 5) -> dict[str, Any]:
    """Run a Google search via Serper and return a compact result payload."""
    key = require_env("SERPER_API_KEY")["SERPER_API_KEY"]
    query = (query or "").strip()
    if not query:
        return {"query": query, "results": [], "error": "Empty query"}

    resp = requests.post(
        SERPER_URL,
        headers={"X-API-KEY": key, "Content-Type": "application/json"},
        json={"q": query, "num": num},
        timeout=25,
    )
    resp.raise_for_status()
    data = resp.json()

    results: list[str] = []
    answer_box = data.get("answerBox") or {}
    if answer_box.get("answer"):
        results.append(f"Answer: {answer_box['answer']}")
    if answer_box.get("snippet"):
        results.append(f"Answer snippet: {answer_box['snippet']}")
    if answer_box.get("title"):
        results.append(f"Answer title: {answer_box['title']}")

    for item in data.get("organic", [])[:num]:
        title = item.get("title") or ""
        snippet = item.get("snippet") or ""
        link = item.get("link") or ""
        results.append(f"{title} | {snippet} | {link}".strip(" |"))

    return {"query": query, "results": results}
