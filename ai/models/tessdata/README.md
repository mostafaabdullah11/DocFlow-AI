# Tesseract models for Arabic pages (AI-02-C)

| File | Model | Version string | Licence | Size | SHA-256 |
|---|---|---|---|---|---|
| `ara.traineddata` | Tesseract `ara`, standard `tessdata` (integer build of `tessdata_best`) | `4.00.00alpha:ara:best2int20180322` | Apache License 2.0 (`LICENSE-Apache-2.0.txt`) | 2,494,806 B | `2005976778bbc14fc56a4ea8d43c6080847aeee72fcc2201488f240daca15c5b` |
| `arnum.traineddata` | DocFlow numeral model (ASCII and Arabic-Indic digits, `, . / - ٫ ٬`) | `docflow-arnum:1.0` | project licence | 387,341 B | `144a85dc3a6debd4535779fd11b99c20ecad0d47050528259e79dfb59fc356d8` |

Both are pinned by `ai/tests/test_arabic_ocr_real.py::test_repository_models_are_shipped_and_pinned`.

## How they are used

`ai/arabic_ocr.arabic_tessdata_dir` builds a private tessdata folder for the Arabic OCR pass (under the system temp
directory, from hard links or copies): the system's `eng`, this `ara` in place of the system's `ara`, and `arnum`.
Tesseract then reads Arabic pages with `ara+eng+arnum`.

Arabic OCR is still **switched on by the deployment**: the folder is used only when the system Tesseract has `ara`
installed (`tesseract-ocr-ara` in the Docker images, owned by M5). Without it, the page keeps the existing
`OCR_LANGUAGE_MISSING:ara` behaviour. Pinning only fixes **which** Arabic model is used. The Debian and Ubuntu
package `tesseract-ocr-ara` installs the smaller `tessdata_fast` model (`4.00.00alpha:ara:synth20170629`), which was
measured lower on the train/dev scans (see `docs/ARABIC_OCR_AI_02_C_FINAL_FIX_REPORT.md`).

## Provenance

* **`ara.traineddata`**: redistributed unmodified from the upstream `tesseract-ocr/tessdata` release 4.1.0
  (Apache-2.0), © the Tesseract OCR project contributors. The bytes were taken from the Arch Linux `extra`
  repository package `tesseract-data-ara` `2:4.1.0-5` (package URL field: `https://github.com/tesseract-ocr/tessdata`,
  licence field: `Apache`). The package archive's SHA-256 (`ffdc369b36a46256a366d81dd39d3ba7f369433246f3d88ca47b89046d42d4dd`)
  matched the entry in the repository database `extra.db` fetched from the same mirror. The database's PGP
  signature was not checked. The full licence text is in [`LICENSE-Apache-2.0.txt`](LICENSE-Apache-2.0.txt).
  `tessdata_best` itself (the float model of the same network, same character set) is distributed only through
  GitHub and was not used.
* **`arnum.traineddata`**: trained by `ai-eval/train_arnum.py` on synthetic one-line number images only (no dataset
  document, layout or label). Training ran in segments continued from checkpoints (6k, 30k, 60k, 100k iterations);
  a fresh run of the script gives an equivalent, not byte-identical, model. Evaluation character error on the
  script's 400 held-apart synthetic lines: 5.9%.
