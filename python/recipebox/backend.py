# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Recipe Box · contributor: Korg (AI assistant)
"""AI backends: manual copy/paste, and any OpenAI-compatible Chat Completions endpoint (standard library only)."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass

from . import RecipeError


@dataclass
class OpenAiConfig:
    base_url: str
    model: str
    api_key: str | None = None
    timeout: float = 120.0

    @classmethod
    def from_env(cls) -> OpenAiConfig:
        base = os.environ.get("RECIPE_AI_BASE_URL")
        if not base:
            raise RecipeError("set RECIPE_AI_BASE_URL (e.g. https://api.openai.com/v1, https://api.x.ai/v1, http://localhost:11434/v1)")
        model = os.environ.get("RECIPE_AI_MODEL")
        if not model:
            raise RecipeError("set RECIPE_AI_MODEL (the model name your endpoint serves)")
        key = os.environ.get("RECIPE_AI_API_KEY") or None
        try:
            secs = float(os.environ.get("RECIPE_AI_TIMEOUT_SECS", "120"))
        except ValueError:
            secs = 120.0
        return cls(base, model, key, secs)


@dataclass
class Backend:
    """kind is 'manual' or 'openai'."""

    kind: str = "manual"
    config: OpenAiConfig | None = None

    @property
    def name(self) -> str:
        return "manual" if self.kind == "manual" else "openai-compatible"

    @property
    def model(self) -> str | None:
        return self.config.model if self.config else None


MANUAL = Backend()


def chat(cfg: OpenAiConfig, system: str, user: str) -> str:
    url = cfg.base_url.rstrip("/") + "/chat/completions"
    body = {"model": cfg.model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}], "temperature": 0.2}
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST", headers={"Content-Type": "application/json"})
    if cfg.api_key:
        req.add_header("Authorization", f"Bearer {cfg.api_key}")
    try:
        with urllib.request.urlopen(req, timeout=cfg.timeout) as resp:
            text = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        excerpt = e.read().decode("utf-8", errors="replace")[:300]
        raise RecipeError(f"AI endpoint returned HTTP {e.code}: {excerpt}") from e
    except (urllib.error.URLError, OSError) as e:
        raise RecipeError(f"could not reach AI endpoint {url}: {e}") from e
    try:
        v = json.loads(text)
    except ValueError as e:
        raise RecipeError(f"AI endpoint did not return JSON: {e}") from e
    try:
        content = v["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        content = None
    if not isinstance(content, str):
        raise RecipeError("AI response has no choices[0].message.content")
    return content
