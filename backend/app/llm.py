"""Provider-agnostic LLM layer.

Every node in the agent talks to `LLM.complete(system, prompt, task=...)`.
Real providers are created through LangChain's `init_chat_model`, so switching
between Groq, OpenAI, Anthropic and Ollama is a one-line env change.

`task` is ignored by real models; the offline `FakeLLM` uses it to pick a
deterministic heuristic so the whole system (API, tests, eval, CI) runs with
zero API keys.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from typing import Any, Protocol

from app.config import DEFAULT_MODELS, get_settings


class LLM(Protocol):
    name: str

    def complete(self, system: str, prompt: str, *, task: str = "generic") -> str: ...


class LangChainLLM:
    def __init__(self, provider: str, model: str, temperature: float = 0.0):
        from langchain.chat_models import init_chat_model

        self.name = f"{provider}:{model}"
        self._model = init_chat_model(model, model_provider=provider, temperature=temperature)

    def complete(self, system: str, prompt: str, *, task: str = "generic") -> str:
        from langchain_core.messages import HumanMessage, SystemMessage

        result = self._model.invoke([SystemMessage(content=system), HumanMessage(content=prompt)])
        content = result.content
        if isinstance(content, list):  # some providers return content blocks
            content = "".join(c.get("text", "") if isinstance(c, dict) else str(c) for c in content)
        return str(content).strip()


@lru_cache
def get_llm() -> LLM:
    settings = get_settings()
    provider = settings.llm_provider.lower()
    if provider == "fake":
        from app.fake_llm import FakeLLM

        return FakeLLM()
    if provider not in DEFAULT_MODELS:
        raise ValueError(f"Unknown LLM_PROVIDER '{provider}'. Use one of {list(DEFAULT_MODELS)} or 'fake'.")
    model = settings.llm_model or DEFAULT_MODELS[provider]
    return LangChainLLM(provider, model, settings.llm_temperature)


_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


def parse_json(text: str, default: dict[str, Any]) -> dict[str, Any]:
    """Extract the first JSON object from a model response. Never raises."""
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
    match = _JSON_RE.search(text)
    if not match:
        return dict(default)
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return dict(default)
    return {**default, **data} if isinstance(data, dict) else dict(default)


def complete_json(llm: LLM, system: str, prompt: str, *, task: str, default: dict[str, Any]) -> dict[str, Any]:
    system = system + "\n\nRespond with a single valid JSON object and nothing else."
    return parse_json(llm.complete(system, prompt, task=task), default)
