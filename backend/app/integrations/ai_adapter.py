
"""Common interface for document extraction adapters."""

from typing import Protocol, runtime_checkable
from app.schemas.documents import DocumentType, ExtractionResult


@runtime_checkable
class AIAdapter(Protocol):
    """Contract implemented by fake and real AI extraction adapters."""

    def extract(
        self,
        file_content: bytes,
        file_name: str,
        document_type: DocumentType,
    ) -> ExtractionResult:
        """Extract structured information from a document.

        Args:
            file_content: Original document bytes.
            file_name: Uploaded document filename.
            document_type: INVOICE or PO.

        Returns:
            ExtractionResult matching the shared document contract.
        """
        ...
