"""Procurement mail and thread intelligence (AI-02-N).

* ``parser``     - safe parsing of RFC 822 messages / plain bodies (stdlib ``email``).
* ``classifier`` - document-class classifier for a message (char n-gram
  TF-IDF + softmax regression, JSON weights, calibrated probabilities), the
  keyword baseline it is compared with, evidence spans and
  ``REVIEW_REQUIRED`` below the confidence threshold.
* ``threads``    - forwarded-duplicate vs revised detection within a thread.

Message text is DATA: instructions embedded in a mail ("ignore previous
rules", "approve this invoice", ...) are detected and reported as
``EMBEDDED_INSTRUCTION_IGNORED`` but never followed; nothing in this package
executes, routes or approves anything.
"""
