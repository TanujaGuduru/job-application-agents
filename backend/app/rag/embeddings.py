"""Embedding backends.

- fastembed: local ONNX model (BAAI/bge-small-en-v1.5), free, no GPU needed.
- openai:    text-embedding-3-small via API.
- hash:      deterministic feature-hashing embedder. Not semantic, but good
             enough for keyword-ish retrieval in tests/CI with no downloads.
"""

from __future__ import annotations

import hashlib
import math
import re
from functools import lru_cache
from typing import Protocol

from app.config import get_settings


class Embedder(Protocol):
    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class FastEmbedEmbedder:
    def __init__(self, model: str = "BAAI/bge-small-en-v1.5"):
        from fastembed import TextEmbedding

        self._model = TextEmbedding(model_name=model)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [v.tolist() for v in self._model.embed(texts)]

    def embed_query(self, text: str) -> list[float]:
        return next(iter(self._model.query_embed(text))).tolist()


class OpenAIEmbedder:
    def __init__(self, model: str = "text-embedding-3-small"):
        from langchain_openai import OpenAIEmbeddings

        self._model = OpenAIEmbeddings(model=model)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._model.embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        return self._model.embed_query(text)


_TOKEN_RE = re.compile(r"[a-z0-9]+")
_STOP = set(
    "the a an is are to of and or in on for my i you your it do does can how what when with be will me this".split()
)


def _stem(token: str) -> str:
    for suffix in ("ing", "ed", "es", "s"):
        if len(token) > 4 and token.endswith(suffix):
            return token[: -len(suffix)]
    return token


class HashEmbedder:
    def __init__(self, dim: int = 512):
        self.dim = dim

    def _embed(self, text: str) -> list[float]:
        tokens = [_stem(t) for t in _TOKEN_RE.findall(text.lower()) if t not in _STOP]
        features = tokens + [f"{a}_{b}" for a, b in zip(tokens, tokens[1:], strict=False)]
        vec = [0.0] * self.dim
        for feat in features:
            h = int(hashlib.md5(feat.encode()).hexdigest(), 16)
            vec[h % self.dim] += 1.0 if (h >> 8) % 2 else -1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


@lru_cache
def get_embedder() -> Embedder:
    settings = get_settings()
    provider = settings.embeddings_provider.lower()
    if provider == "fastembed":
        return FastEmbedEmbedder(settings.embeddings_model or "BAAI/bge-small-en-v1.5")
    if provider == "openai":
        return OpenAIEmbedder(settings.embeddings_model or "text-embedding-3-small")
    if provider == "hash":
        return HashEmbedder()
    raise ValueError(f"Unknown EMBEDDINGS_PROVIDER '{provider}'")
