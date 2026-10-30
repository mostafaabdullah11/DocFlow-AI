"""Replay cache for evaluation runs. NOT used by the production pipeline.

Wraps a Gemini model so that each (model, document type, text) is sent to the
API at most once. Later requests for the same input are answered from a JSON
file and reported with ``cached=True`` and zero API attempts. This keeps a
three-way comparison (rules / Gemini-only / hybrid) paired - both Gemini-based
modes see the identical Gemini response - and keeps API usage to one call per
document.

Only successful, schema-valid responses are stored; failures are never cached.
The file contains document text excerpts from the evaluated files and token
counts. It never contains the API key.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from ai.llm_extractor import CallInfo, LLMDocument
from ai.schemas import DocumentType


class CacheMiss(RuntimeError):
    """Offline replay was requested but the input was never recorded."""


class ReplayCachedModel:
    def __init__(self, inner, path: str | Path, *, offline: bool = False) -> None:
        self.inner = inner
        self.path = Path(path)
        self.offline = offline
        self.last_call: CallInfo | None = None
        self._store: dict = {}

        if self.path.is_file():
            self._store = json.loads(self.path.read_text(encoding="utf-8"))

    @property
    def model(self) -> str | None:
        return getattr(self.inner, "model", None)

    def _key(self, text: str, document_type: DocumentType) -> str:
        raw = f"{self.model}|{document_type.value}|{text}".encode("utf-8")

        return hashlib.sha256(raw).hexdigest()

    def extract_document(self, text: str, document_type: DocumentType) -> LLMDocument:
        key = self._key(text, document_type)
        entry = self._store.get(key)

        if entry is not None:
            call = entry["call"]
            self.last_call = CallInfo(
                model=self.model,
                attempts=0,
                latency_ms=call.get("latency_ms"),
                input_tokens=call.get("input_tokens"),
                output_tokens=call.get("output_tokens"),
                thought_tokens=call.get("thought_tokens"),
                cached=True,
            )

            return LLMDocument.model_validate(entry["document"])

        if self.offline:
            raise CacheMiss("input was not recorded; offline replay cannot call the API")

        document = self.inner.extract_document(text, document_type)
        info = getattr(self.inner, "last_call", None)
        self.last_call = info

        self._store[key] = {
            "document": document.model_dump(),
            "call": {
                "latency_ms": getattr(info, "latency_ms", None),
                "input_tokens": getattr(info, "input_tokens", None),
                "output_tokens": getattr(info, "output_tokens", None),
                "thought_tokens": getattr(info, "thought_tokens", None),
                "attempts": getattr(info, "attempts", None),
            },
        }
        self._save()

        return document

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(self.path.suffix + ".tmp")
        temp.write_text(json.dumps(self._store, indent=2, ensure_ascii=False), encoding="utf-8")
        temp.replace(self.path)
