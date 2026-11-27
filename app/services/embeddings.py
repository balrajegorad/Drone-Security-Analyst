"""Text embeddings, shared by indexing and search.

Default backend: sentence-transformers all-MiniLM-L6-v2 (384-d), loaded lazily so
importing the app (or running unit tests) never downloads a model.

Set EMBEDDING_BACKEND=hash for a deterministic, dependency-free 384-d embedding
(hashing trick). Useful for CI and offline demos - retrieval quality is lexical, not
semantic, so use the real model for the actual demo.
"""

import hashlib
import math
import os
import re

EMBEDDING_DIM = 384
_model = None


def _hash_embed(text: str) -> list[float]:
    vec = [0.0] * EMBEDDING_DIM
    for token in re.findall(r"[a-z0-9]+", text.lower()):
        digest = hashlib.md5(token.encode()).digest()
        index = int.from_bytes(digest[:4], "little") % EMBEDDING_DIM
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        vec[index] += sign
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def _get_model():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer("all-MiniLM-L6-v2")
    return _model


def embed_text(text: str) -> list[float]:
    if os.getenv("EMBEDDING_BACKEND", "sentence-transformers").lower() == "hash":
        return _hash_embed(text)
    return _get_model().encode(text).tolist()
