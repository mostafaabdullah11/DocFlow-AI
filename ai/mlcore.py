"""Small, deterministic machine-learning core used by AI-02 (numpy only).

* ``LogisticModel`` - binary logistic regression (candidate ranker, F-01).
* ``SoftmaxModel`` + ``HashingTfidf`` - multinomial text classifiers
  (copilot intents F-04, mail/thread classification F-33).
* ``isotonic_fit`` / ``isotonic_apply`` - pool-adjacent-violators calibration (RQ2).
* ``expected_calibration_error``, ``bootstrap_ci``, ``mcnemar`` - research statistics.

Models are saved as plain JSON (weights, feature names, schema version and a
training-data manifest hash). Nothing is ever loaded with pickle, so a model
file cannot execute code. Training is plain full-batch gradient descent with a
fixed iteration count: the same data always gives the same weights.
"""
from __future__ import annotations

import json
import math
import re
import zlib
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

SCHEMA_VERSION = 1


def _sigmoid(z: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(z, -35, 35)))


@dataclass
class LogisticModel:
    feature_names: list[str]
    weights: list[float] = field(default_factory=list)
    bias: float = 0.0
    mean: list[float] = field(default_factory=list)
    scale: list[float] = field(default_factory=list)
    meta: dict = field(default_factory=dict)

    def _standardize(self, X: np.ndarray) -> np.ndarray:
        return (X - np.asarray(self.mean)) / np.asarray(self.scale)

    def fit(self, X, y, l2: float = 0.01, iterations: int = 600, learning_rate: float = 0.5,
            class_weight: str | None = "balanced") -> "LogisticModel":
        X = np.asarray(X, dtype=float)
        y = np.asarray(y, dtype=float)
        mean = X.mean(axis=0)
        scale = X.std(axis=0)
        scale[scale < 1e-9] = 1.0
        self.mean, self.scale = mean.tolist(), scale.tolist()
        Z = self._standardize(X)
        n, d = Z.shape
        w = np.zeros(d)
        b = 0.0
        if class_weight == "balanced" and 0 < y.sum() < n:
            pos = n / (2 * y.sum())
            neg = n / (2 * (n - y.sum()))
            sample_w = np.where(y > 0.5, pos, neg)
        else:
            sample_w = np.ones(n)
        for _ in range(iterations):
            p = _sigmoid(Z @ w + b)
            g = (p - y) * sample_w
            w -= learning_rate * (Z.T @ g / n + l2 * w)
            b -= learning_rate * g.mean()
        self.weights, self.bias = w.tolist(), float(b)
        return self

    def decision(self, X) -> np.ndarray:
        X = np.atleast_2d(np.asarray(X, dtype=float))
        return self._standardize(X) @ np.asarray(self.weights) + self.bias

    def predict_proba(self, X) -> np.ndarray:
        return _sigmoid(self.decision(X))

    def contributions(self, x) -> list[tuple[str, float]]:
        """(feature, weight x standardized value) sorted by absolute size."""

        z = self._standardize(np.asarray(x, dtype=float))
        parts = z * np.asarray(self.weights)
        order = np.argsort(-np.abs(parts))
        return [(self.feature_names[i], float(parts[i])) for i in order]

    def to_dict(self) -> dict:
        return {
            "schema_version": SCHEMA_VERSION, "type": "logistic",
            "feature_names": self.feature_names, "weights": [round(v, 6) for v in self.weights],
            "bias": round(self.bias, 6), "mean": [round(v, 6) for v in self.mean],
            "scale": [round(v, 6) for v in self.scale], "meta": self.meta,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "LogisticModel":
        if data.get("schema_version") != SCHEMA_VERSION or data.get("type") != "logistic":
            raise ValueError("unsupported logistic model file")
        return cls(data["feature_names"], data["weights"], data["bias"],
                   data["mean"], data["scale"], data.get("meta", {}))


# ---------------------------------------------------------------------------
# Text features
# ---------------------------------------------------------------------------

def stable_hash(text: str) -> int:
    return zlib.crc32(text.encode("utf-8"))


_WORD = re.compile(r"\w+", re.UNICODE)


@dataclass
class HashingTfidf:
    """Character n-gram (and word) hashing TF-IDF, L2-normalized.

    Character n-grams are language-agnostic, which suits mixed Arabic/English
    text. Buckets are stable (CRC32), so a JSON model is portable.
    """

    dim: int = 4096
    ngram_min: int = 2
    ngram_max: int = 5
    words: bool = True
    idf: list[float] = field(default_factory=list)

    def _features(self, text: str) -> dict[int, float]:
        counts: dict[int, float] = {}
        padded = f" {text} "
        for n in range(self.ngram_min, self.ngram_max + 1):
            for i in range(len(padded) - n + 1):
                gram = padded[i:i + n]
                if gram.strip():
                    h = stable_hash("c" + gram) % self.dim
                    counts[h] = counts.get(h, 0.0) + 1.0
        if self.words:
            tokens = _WORD.findall(text)
            for i, token in enumerate(tokens):
                h = stable_hash("w" + token) % self.dim
                counts[h] = counts.get(h, 0.0) + 1.0
                if i + 1 < len(tokens):
                    h = stable_hash("b" + token + " " + tokens[i + 1]) % self.dim
                    counts[h] = counts.get(h, 0.0) + 1.0
        return counts

    def fit(self, texts: list[str]) -> "HashingTfidf":
        df = np.zeros(self.dim)
        for text in texts:
            for h in self._features(text):
                df[h] += 1
        n = len(texts)
        self.idf = (np.log((1 + n) / (1 + df)) + 1.0).tolist()
        return self

    def transform(self, texts: list[str]) -> np.ndarray:
        idf = np.asarray(self.idf)
        X = np.zeros((len(texts), self.dim))
        for row, text in enumerate(texts):
            for h, c in self._features(text).items():
                X[row, h] = (1.0 + math.log(c)) * idf[h]
            norm = np.linalg.norm(X[row])
            if norm > 0:
                X[row] /= norm
        return X

    def to_dict(self) -> dict:
        return {"dim": self.dim, "ngram_min": self.ngram_min, "ngram_max": self.ngram_max,
                "words": self.words, "idf": [round(v, 5) for v in self.idf]}

    @classmethod
    def from_dict(cls, data: dict) -> "HashingTfidf":
        return cls(data["dim"], data["ngram_min"], data["ngram_max"], data["words"], data["idf"])


@dataclass
class SoftmaxModel:
    classes: list[str]
    vectorizer: HashingTfidf
    W: list[list[float]] = field(default_factory=list)
    b: list[float] = field(default_factory=list)
    meta: dict = field(default_factory=dict)
    multilabel: bool = False

    def fit(self, texts: list[str], labels, l2: float = 1e-4, iterations: int = 300,
            learning_rate: float = 2.0) -> "SoftmaxModel":
        """``labels``: class names (single-label) or lists of class names (multilabel)."""

        self.vectorizer.fit(texts)
        X = self.vectorizer.transform(texts)
        k = len(self.classes)
        index = {c: i for i, c in enumerate(self.classes)}
        Y = np.zeros((len(texts), k))
        for row, label in enumerate(labels):
            for name in ([label] if isinstance(label, str) else label):
                Y[row, index[name]] = 1.0
        W = np.zeros((X.shape[1], k))
        b = np.zeros(k)
        n = len(texts)
        for _ in range(iterations):
            logits = X @ W + b
            if self.multilabel:
                P = _sigmoid(logits)
            else:
                logits -= logits.max(axis=1, keepdims=True)
                P = np.exp(logits)
                P /= P.sum(axis=1, keepdims=True)
            G = (P - Y) / n
            W -= learning_rate * (X.T @ G + l2 * W)
            b -= learning_rate * G.sum(axis=0)
        self.W, self.b = W.tolist(), b.tolist()
        return self

    def predict_proba(self, texts: list[str]) -> np.ndarray:
        X = self.vectorizer.transform(texts)
        logits = X @ np.asarray(self.W) + np.asarray(self.b)
        if self.multilabel:
            return _sigmoid(logits)
        logits -= logits.max(axis=1, keepdims=True)
        P = np.exp(logits)
        return P / P.sum(axis=1, keepdims=True)

    def to_dict(self) -> dict:
        W = np.asarray(self.W)
        nonzero = {str(i): [round(v, 5) for v in W[i]] for i in range(W.shape[0]) if np.any(np.abs(W[i]) > 1e-6)}
        return {"schema_version": SCHEMA_VERSION, "type": "softmax", "classes": self.classes,
                "multilabel": self.multilabel, "vectorizer": self.vectorizer.to_dict(),
                "W_rows": nonzero, "rows": W.shape[0], "b": [round(v, 6) for v in self.b], "meta": self.meta}

    @classmethod
    def from_dict(cls, data: dict) -> "SoftmaxModel":
        if data.get("schema_version") != SCHEMA_VERSION or data.get("type") != "softmax":
            raise ValueError("unsupported softmax model file")
        W = np.zeros((data["rows"], len(data["classes"])))
        for i, row in data["W_rows"].items():
            W[int(i)] = row
        return cls(data["classes"], HashingTfidf.from_dict(data["vectorizer"]), W.tolist(),
                   data["b"], data.get("meta", {}), data.get("multilabel", False))


def save_json(model, path: str | Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(model.to_dict() if hasattr(model, "to_dict") else model, handle, ensure_ascii=False,
                  separators=(",", ":"))


def load_json(path: str | Path) -> dict:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


# ---------------------------------------------------------------------------
# Calibration and statistics
# ---------------------------------------------------------------------------

def isotonic_fit(scores, labels) -> dict:
    """Pool-adjacent-violators fit. Returns {'x': thresholds, 'y': calibrated values}."""

    pairs = sorted(zip(map(float, scores), map(float, labels)))
    blocks: list[list[float]] = []   # [sum_y, count, min_x, max_x]
    for x, y in pairs:
        blocks.append([y, 1.0, x, x])
        while len(blocks) > 1 and blocks[-2][0] / blocks[-2][1] > blocks[-1][0] / blocks[-1][1]:
            s, c, lo, hi = blocks.pop()
            blocks[-1][0] += s
            blocks[-1][1] += c
            blocks[-1][3] = hi
    xs, ys = [], []
    for s, c, lo, hi in blocks:
        xs.extend([lo, hi])
        ys.extend([s / c, s / c])
    return {"x": [round(v, 6) for v in xs], "y": [round(v, 6) for v in ys]}


def isotonic_apply(curve: dict, score: float) -> float:
    xs, ys = curve["x"], curve["y"]
    if not xs:
        return float(score)
    return float(np.interp(score, xs, ys))


def expected_calibration_error(scores, labels, bins: int = 10) -> float:
    scores = np.asarray(scores, dtype=float)
    labels = np.asarray(labels, dtype=float)
    if scores.size == 0:
        return float("nan")
    edges = np.linspace(0, 1, bins + 1)
    total = 0.0
    for i in range(bins):
        lo, hi = edges[i], edges[i + 1]
        mask = (scores >= lo) & ((scores < hi) if i < bins - 1 else (scores <= hi))
        if mask.any():
            total += mask.sum() / scores.size * abs(scores[mask].mean() - labels[mask].mean())
    return float(total)


def reliability_bins(scores, labels, bins: int = 10) -> list[dict]:
    scores = np.asarray(scores, dtype=float)
    labels = np.asarray(labels, dtype=float)
    edges = np.linspace(0, 1, bins + 1)
    out = []
    for i in range(bins):
        lo, hi = edges[i], edges[i + 1]
        mask = (scores >= lo) & ((scores < hi) if i < bins - 1 else (scores <= hi))
        out.append({"lo": round(lo, 2), "hi": round(hi, 2), "count": int(mask.sum()),
                    "mean_score": float(scores[mask].mean()) if mask.any() else None,
                    "accuracy": float(labels[mask].mean()) if mask.any() else None})
    return out


def bootstrap_ci(values, resamples: int = 1000, seed: int = 2026, level: float = 0.95) -> tuple[float, float]:
    """Percentile bootstrap CI of the mean of ``values`` (fixed seed)."""

    values = np.asarray(values, dtype=float)
    if values.size == 0:
        return (float("nan"), float("nan"))
    rng = np.random.default_rng(seed)
    means = rng.choice(values, size=(resamples, values.size), replace=True).mean(axis=1)
    alpha = (1 - level) / 2
    return (float(np.quantile(means, alpha)), float(np.quantile(means, 1 - alpha)))


def mcnemar(a_correct, b_correct) -> dict:
    """Exact (binomial) McNemar test on paired correctness of A and B."""

    a = np.asarray(a_correct, dtype=bool)
    b = np.asarray(b_correct, dtype=bool)
    b_only = int((~a & b).sum())
    a_only = int((a & ~b).sum())
    n = a_only + b_only
    if n == 0:
        return {"a_only": a_only, "b_only": b_only, "p_value": 1.0}
    k = min(a_only, b_only)
    p = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return {"a_only": a_only, "b_only": b_only, "p_value": min(1.0, 2 * p)}


def macro_f1(truth: list[str], predicted: list[str], classes: list[str]) -> dict:
    per = {}
    for c in classes:
        tp = sum(t == c and p == c for t, p in zip(truth, predicted))
        fp = sum(t != c and p == c for t, p in zip(truth, predicted))
        fn = sum(t == c and p != c for t, p in zip(truth, predicted))
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per[c] = {"precision": precision, "recall": recall, "f1": f1, "support": tp + fn}
    present = [c for c in classes if per[c]["support"] > 0]
    return {"macro_f1": float(np.mean([per[c]["f1"] for c in present])) if present else 0.0,
            "per_class": per}


def confusion(truth: list[str], predicted: list[str], classes: list[str]) -> list[list[int]]:
    index = {c: i for i, c in enumerate(classes)}
    M = [[0] * len(classes) for _ in classes]
    for t, p in zip(truth, predicted):
        if t in index and p in index:
            M[index[t]][index[p]] += 1
    return M
