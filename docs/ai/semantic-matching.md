# Semantic (Bilingual) Invoice → PO Matching (AI-02-P)

**Owner:** M2. Module `ai/intelligence/semantic.py` + `hybrid_matching.py`. See [intelligence.md](intelligence.md#hybrid-matching-hybrid_matchingrank--decide) for the decision policy.

## The embedder actually used

The plan prefers a local multilingual sentence-embedding model. **None is available offline on this machine, and downloading one was out of scope** (no network in default paths). The code therefore has two embedders:

* **`ConceptEmbedder` (default, `bilingual-concepts-v1`)** is deterministic and has no model download. Its vector concatenates two parts:
  * a **concept bag** over `ai/lexicon/concepts.json`: 41 procurement concepts, each with English and Arabic surface forms (steel/حديد، door/باب، chair/كرسي، installation/تركيب، ...). Arabic is light-stemmed;
  * a hashed **character-trigram** vector (512 dims) for spelling-level similarity within one language.
  The concept part has weight 0.75. The similarity is cosine, clipped to [0, 1].
* **`OnnxEmbedder` (optional)**: set `DOCFLOW_EMBEDDING_MODEL_DIR` to a folder with `model.onnx` and `tokenizer.json` (e.g. an exported multilingual MiniLM). Mean pooling is used. It needs `onnxruntime` and `tokenizers`, which are not installed here, so it is **untested**. If it fails to load, the concept embedder is used and the reason is reported by `embedder_status()`.

`embedder_status()` reports which embedder ran and why. The RQ11 results record it.

## Bias and limits of the concept embedder

* It recognises only the concepts in the lexicon. An Arabic item outside the 41 concepts matches an English PO line only through amounts, quantities and the other anchors.
* The lexicon was written by M2. D10 item names are drawn from the same vocabulary, so RQ11 **overstates** cross-language performance on real data. The rules-vs-hybrid comparison is still meaningful because both use the same data.
* A real multilingual model, evaluated on D3-style hand-made documents, is the proper next step.

## Measured (D10 test, 187 groups)

Cross-language groups (AR invoice, EN PO): recall@1 rules 94.7% vs hybrid **98.7%**, recall@3 100% for both. Same-language groups: 98.7% for both. ROC-AUC of the calibrated confidence 0.980, ECE 0.057. Decisions: 65 auto-associations with **precision 100%**, 43 sent to review (manual review rate 23%), 79 unmatched. **No group without a correct PO was auto-associated (37/37).** p95 latency 12.7–18.8 ms per invoice across runs (machine-dependent).
