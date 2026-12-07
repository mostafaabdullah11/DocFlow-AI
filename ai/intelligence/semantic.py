"""Local, pinned multilingual text similarity for matching (AI-02-P).

The task asks for a pinned local multilingual embedding model. None is
available offline in this environment (the only local model found is an
English-only one), and downloading one is not allowed. So:

* ``ConceptEmbedder`` (default, always available, version
  ``bilingual-concepts-v1``): a deterministic bilingual embedding built from
  - a concept bag over ``ai/lexicon/concepts.json`` (English and Arabic
    surface forms of procurement concepts, Arabic light-stemmed), which is
    what lets an Arabic description match an English one;
  - character-trigram hashing of the normalized text (spelling variants,
    same-language paraphrases).
  The two parts are L2-normalized and weighted 0.75 / 0.25.
* ``load_embedder()`` uses a local ONNX sentence-embedding model instead when
  ``DOCFLOW_EMBEDDING_MODEL_DIR`` points to a directory with ``model.onnx``
  and ``tokenizer.json`` and ``onnxruntime`` + ``tokenizers`` are installed.
  Nothing is ever downloaded. If loading fails, the concept embedder is used
  and the reason is reported (``embedder_status()``).

Limitation (documented): the concept lexicon covers the procurement
vocabulary of the project's datasets; words outside it fall back to
character similarity, which cannot cross languages.
"""
from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from pathlib import Path

import numpy as np

from ai.intelligence.normalize import matching_key
from ai.mlcore import stable_hash

CONCEPTS_PATH = Path(__file__).resolve().parent.parent / "lexicon" / "concepts.json"
TRIGRAM_DIM = 512
CONCEPT_WEIGHT = 0.75

_AR_PREFIXES = ("وال", "بال", "كال", "فال", "لل", "ال", "و", "ب", "ل")
_AR_SUFFIXES = ("ات", "ون", "ين", "ها", "ية", "يه", "ه", "ي")


def arabic_stem(word: str) -> str:
    """Light stemmer: strip one common prefix and one suffix, keep >= 2 letters."""

    if not re.search("[ء-ي]", word):
        return word
    for prefix in _AR_PREFIXES:
        if word.startswith(prefix) and len(word) - len(prefix) >= 3:
            word = word[len(prefix):]
            break
    for suffix in _AR_SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= 2:
            word = word[: -len(suffix)]
            break
    return word


def _norm_tokens(text: str) -> list[str]:
    return [arabic_stem(t) for t in matching_key(text).split()]


@lru_cache(maxsize=1)
def _concepts() -> tuple[list[str], dict[tuple[str, ...], int], str]:
    data = json.loads(CONCEPTS_PATH.read_text(encoding="utf-8"))
    names = sorted(data["concepts"])
    index: dict[tuple[str, ...], int] = {}
    for i, name in enumerate(names):
        for form in data["concepts"][name]:
            key = tuple(_norm_tokens(form))
            if key:
                index.setdefault(key, i)
    return names, index, data.get("version", "concepts")


class ConceptEmbedder:
    name = "bilingual-concepts-v1"

    def __init__(self):
        self.concept_names, self.index, self.lexicon_version = _concepts()
        self.max_len = max(len(k) for k in self.index) if self.index else 1
        self.version = f"{self.name}+{self.lexicon_version}"

    def concepts_of(self, text: str) -> list[str]:
        tokens = _norm_tokens(text)
        found, i = [], 0
        while i < len(tokens):
            for n in range(min(self.max_len, len(tokens) - i), 0, -1):
                hit = self.index.get(tuple(tokens[i:i + n]))
                if hit is not None:
                    found.append(self.concept_names[hit])
                    i += n
                    break
            else:
                i += 1
        return found

    def embed(self, text: str) -> np.ndarray:
        concept = np.zeros(len(self.concept_names))
        for name in self.concepts_of(text):
            concept[self.concept_names.index(name)] = 1.0
        grams = np.zeros(TRIGRAM_DIM)
        key = f" {matching_key(text)} "
        for i in range(len(key) - 2):
            grams[stable_hash(key[i:i + 3]) % TRIGRAM_DIM] += 1.0
        parts = []
        for vec, weight in ((concept, CONCEPT_WEIGHT), (grams, 1 - CONCEPT_WEIGHT)):
            norm = np.linalg.norm(vec)
            parts.append(vec / norm * np.sqrt(weight) if norm else vec)
        return np.concatenate(parts)

    def similarity(self, a: str, b: str) -> float:
        va, vb = self.embed(a or ""), self.embed(b or "")
        na, nb = np.linalg.norm(va), np.linalg.norm(vb)
        if not na or not nb:
            return 0.0
        return float(np.clip(va @ vb / (na * nb), 0.0, 1.0))


class OnnxEmbedder:  # pragma: no cover - needs a local model that is not shipped
    def __init__(self, folder: Path):
        import onnxruntime  # noqa: F401
        from tokenizers import Tokenizer

        self.session = __import__("onnxruntime").InferenceSession(str(folder / "model.onnx"),
                                                                  providers=["CPUExecutionProvider"])
        self.tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        self.version = f"onnx:{folder.name}"
        self.name = self.version

    def embed(self, text: str) -> np.ndarray:
        enc = self.tokenizer.encode(text or "")
        ids = np.asarray([enc.ids], dtype=np.int64)
        mask = np.asarray([enc.attention_mask], dtype=np.int64)
        inputs = {"input_ids": ids, "attention_mask": mask}
        names = {i.name for i in self.session.get_inputs()}
        if "token_type_ids" in names:
            inputs["token_type_ids"] = np.zeros_like(ids)
        out = self.session.run(None, inputs)[0][0]
        vec = (out * mask[0][:, None]).sum(0) / max(mask.sum(), 1)
        return vec / (np.linalg.norm(vec) or 1.0)

    def similarity(self, a: str, b: str) -> float:
        return float(np.clip(self.embed(a) @ self.embed(b), 0.0, 1.0))


_STATUS = {"embedder": None, "reason": None}


@lru_cache(maxsize=1)
def load_embedder():
    folder = os.getenv("DOCFLOW_EMBEDDING_MODEL_DIR")
    if folder:
        try:
            embedder = OnnxEmbedder(Path(folder))
            _STATUS.update(embedder=embedder.version, reason="local ONNX model")
            return embedder
        except Exception as exc:  # pragma: no cover - environment dependent
            _STATUS.update(reason=f"local model not loaded ({type(exc).__name__}); using concept embedder")
    embedder = ConceptEmbedder()
    _STATUS.update(embedder=embedder.version,
                   reason=_STATUS["reason"] or "no local multilingual model configured; built-in concept embedder")
    return embedder


def embedder_status() -> dict:
    load_embedder()
    return dict(_STATUS)


def similarity(a: str, b: str) -> float:
    return load_embedder().similarity(a, b)
