"""Train the intelligence models (JSON weights, deterministic, offline).

    python ai-eval/train_intelligence.py

* ai/models/copilot_intents_v1.json   - intent classifier, D8 train split (AI-02-J/R)
* ai/models/mail_classifier_v1.json   - mail classifier, D9 train split; temperature on D9 dev (AI-02-N)
* ai/models/matching_calibration_v1.json - Platt scaling of hybrid matching scores, D10 dev split (AI-02-P)

Test splits are never used here.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from ai.mlcore import HashingTfidf, LogisticModel, SoftmaxModel, save_json  # noqa: E402

DATA = HERE / "datasets"
MODELS = ROOT / "ai" / "models"


def load(name: str) -> list[dict]:
    return json.loads((DATA / name / f"{name.lower()}.json").read_text(encoding="utf-8"))


def manifest_hash(name: str) -> str:
    return json.loads((DATA / name / "manifest.json").read_text(encoding="utf-8"))["sha256"]


COPILOT_CLASSES_EXTRA = ("UNSUPPORTED",)


def _copilot_model(texts: list[str], labels: list[str], classes: list[str]) -> SoftmaxModel:
    model = SoftmaxModel(classes, HashingTfidf(dim=8192, ngram_min=2, ngram_max=5, words=True))
    return model.fit(texts, labels, l2=1e-4, iterations=400, learning_rate=4.0)


def _logits(model: SoftmaxModel, texts: list[str]) -> np.ndarray:
    return model.vectorizer.transform(texts) @ np.asarray(model.W) + np.asarray(model.b)


def _softmax(z: np.ndarray) -> np.ndarray:
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


def domain_terms(rows: list[dict]) -> set[str]:
    """Words seen in >= 3 in-scope training questions and in no out-of-scope one."""

    from ai.intelligence.semantic import _norm_tokens

    inside, outside = {}, set()
    for r in rows:
        tokens = set(_norm_tokens(r["question"]))
        if r["intent"] == "UNSUPPORTED":
            outside |= tokens
        else:
            for t in tokens:
                inside[t] = inside.get(t, 0) + 1
    return {t for t, c in inside.items() if c >= 3 and t not in outside and len(t) > 2}


def train_copilot() -> dict:
    """Intent model on D8 train. Temperature and the decision rule (domain-term
    gate, UNSUPPORTED margin, intent threshold) are chosen on OUT-OF-FOLD
    predictions where each fold holds out one question TEMPLATE (template % 3),
    i.e. unseen wording. test_internal is never used here."""

    from ai.intelligence.copilot.nlu import INTENTS, decide, in_domain, prepare

    classes = list(INTENTS) + list(COPILOT_CLASSES_EXTRA)
    rows = [r for r in load("D8") if r["split"] == "train"]
    texts = [prepare(r["question"]) for r in rows]
    labels = [r["intent"] for r in rows]
    folds = [r.get("template", i) % 3 for i, r in enumerate(rows)]

    oof = np.zeros((len(rows), len(classes)))
    gate = np.zeros(len(rows), dtype=bool)
    for f in range(3):
        tr = [i for i in range(len(rows)) if folds[i] != f]
        te = [i for i in range(len(rows)) if folds[i] == f]
        m = _copilot_model([texts[i] for i in tr], [labels[i] for i in tr], classes)
        oof[te] = _logits(m, [texts[i] for i in te])
        terms = frozenset(domain_terms([rows[i] for i in tr]))
        for i in te:
            gate[i] = in_domain(rows[i]["question"], terms)     # same gate as at runtime (incl. lexicon concepts)
    y = np.asarray([classes.index(lbl) for lbl in labels])

    best_t = (float("inf"), 1.0)
    for t in np.arange(0.25, 5.01, 0.05):
        p = _softmax(oof / t)
        nll = float(-np.log(p[np.arange(len(y)), y] + 1e-12).mean())
        if nll < best_t[0] - 1e-12:
            best_t = (nll, round(float(t), 2))
    probs = _softmax(oof / best_t[1])
    unsupported = classes.index("UNSUPPORTED")
    in_scope = y != unsupported
    best = (-1.0, None)
    for use_gate in (False, True):
        for margin in (-1.0, 0.0, 0.1, 0.2, 0.3, 0.5, 1.1):
            for thr in np.arange(0.0, 0.601, 0.05):
                rule = {"use_gate": use_gate, "margin": margin, "threshold": round(float(thr), 2)}
                pred = np.asarray([classes.index(decide(classes, probs[i], bool(gate[i]), rule)[0])
                                   for i in range(len(rows))])
                score = 0.5 * float((pred[in_scope] == y[in_scope]).mean()) +                     0.5 * float((pred[~in_scope] == unsupported).mean())
                if score > best[0] + 1e-12:
                    best = (score, rule)

    model = _copilot_model(texts, labels, classes)
    model.meta = {"trained_on": "D8 train", "examples": len(rows), "d8_sha256": manifest_hash("D8")}
    save_json({"schema_version": 1, "model": model.to_dict(), "temperature": best_t[1], "decision": best[1],
               "domain_terms": sorted(domain_terms(rows)),
               "calibration": {"method": "template-grouped 3-fold out-of-fold on D8 train",
                               "oof_nll": round(best_t[0], 4), "oof_balanced_score": round(best[0], 4)}},
              MODELS / "copilot_intents_v1.json")
    return {"examples": len(rows), "temperature": best_t[1], "decision": best[1],
            "oof_balanced_score": round(best[0], 4)}


def mail_text(r: dict) -> str:
    from ai.intelligence.mail.classifier import model_text

    return model_text(r["subject"], r["body"])


def train_mail() -> dict:
    from ai.intelligence.mail.classifier import CLASSES, _prep

    data = load("D9")
    train = [r for r in data if r["split"] == "train"]
    dev = [r for r in data if r["split"] == "dev"]
    model = SoftmaxModel(list(CLASSES), HashingTfidf(dim=8192, ngram_min=2, ngram_max=5, words=True))
    model.fit([_prep(mail_text(r)) for r in train], [r["label"] for r in train], l2=1e-4, iterations=400,
              learning_rate=4.0)
    # temperature scaling on dev (minimum negative log-likelihood)
    X = model.vectorizer.transform([_prep(mail_text(r)) for r in dev])
    logits = X @ np.asarray(model.W) + np.asarray(model.b)
    y = np.asarray([CLASSES.index(r["label"]) for r in dev])
    best = (float("inf"), 1.0)
    for t in np.arange(0.25, 5.01, 0.05):
        z = logits / t
        z = z - z.max(axis=1, keepdims=True)
        logp = z - np.log(np.exp(z).sum(axis=1, keepdims=True))
        nll = float(-logp[np.arange(len(y)), y].mean())
        if nll < best[0] - 1e-12:
            best = (nll, round(float(t), 2))
    model.meta = {"trained_on": "D9 train", "examples": len(train), "d9_sha256": manifest_hash("D9")}
    save_json({"schema_version": 1, "model": model.to_dict(), "temperature": best[1],
               "temperature_fitted_on": "D9 dev", "dev_nll": round(best[0], 4)}, MODELS / "mail_classifier_v1.json")
    return {"examples": len(train), "temperature": best[1]}


def train_matching_calibration() -> dict:
    import ai.intelligence.hybrid_matching as hm

    # raw scores (identity calibration while fitting)
    path = hm.CALIBRATION_PATH
    if path.exists():
        path.unlink()
    scores, labels = [], []
    for group in (g for g in load("D10") if g["split"] == "dev"):
        for c in hm.rank(group["invoice"], group["purchase_orders"], top=10):
            scores.append([c.candidate_score])
            labels.append(1.0 if c.po_id == group["answer"] else 0.0)
    model = LogisticModel(["candidate_score"]).fit(np.asarray(scores), np.asarray(labels), l2=0.001, iterations=3000,
                                                   learning_rate=0.5, class_weight=None)
    w, b, mean, scale = model.weights[0], model.bias, model.mean[0], model.scale[0]
    a = w / scale
    b0 = b - w * mean / scale
    params = {"schema_version": 1, "method": "platt", "a": round(a, 6), "b": round(b0, 6),
              "fitted_on": "D10 dev", "pairs": len(labels), "positives": int(sum(labels)),
              "d10_sha256": manifest_hash("D10")}
    path.write_text(json.dumps(params, indent=2) + "\n", encoding="utf-8")
    return params


def main() -> int:
    print("copilot:", train_copilot())
    print("mail:", train_mail())
    print("matching calibration:", train_matching_calibration())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
