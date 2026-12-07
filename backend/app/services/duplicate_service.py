from unicodedata import normalize as unicode_normalize
from uuid import NAMESPACE_URL, uuid5

from app.schemas.workspace import DuplicateFlag
from app.services.validation_service import (
    get_extracted_data,
)


def normalize(value) -> str:

    text = unicode_normalize(
        "NFKC",
        str(value or ""),
    )

    return " ".join(
        text.split()
    ).casefold()


def normalize_number(value) -> str:

    return "".join(
        character
        for character in normalize(value)
        if character.isalnum()
    )


def document_number(document) -> str:

    data = get_extracted_data(document)

    return (
        getattr(data, "invoice_number", None)
        or getattr(data, "po_number", None)
        or ""
    )


def match_basis(
    supplier_a,
    number_a,
    hash_a,
    supplier_b,
    number_b,
    hash_b,
) -> list[str]:

    supplier_a = normalize(supplier_a)
    supplier_b = normalize(supplier_b)

    number_a = normalize_number(number_a)
    number_b = normalize_number(number_b)

    basis = []

    if (
        supplier_a
        and number_a
        and supplier_a == supplier_b
        and number_a == number_b
    ):
        basis.append(
            "SUPPLIER_AND_NUMBER"
        )

    if hash_a and hash_b and hash_a == hash_b:
        basis.append(
            "SAME_FILE_HASH"
        )

    return basis


def detect_duplicates(
    entries,
) -> list[DuplicateFlag]:

    result = []

    # Stable sorting preserves insertion order
    # when two upload timestamps are identical.

    ordered = sorted(
        entries,
        key=lambda entry: entry.document.created_at,
    )

    for index, newer in enumerate(ordered):

        current = newer.document

        if current.document_type != "INVOICE":
            continue

        current_data = get_extracted_data(current)

        for older in ordered[:index]:

            matched = older.document

            if matched.document_type != "INVOICE":
                continue

            if matched.company_id != current.company_id:
                continue

            matched_data = get_extracted_data(matched)

            basis = match_basis(
                getattr(current_data, "supplier_name", None),
                document_number(current),
                newer.digest,
                getattr(matched_data, "supplier_name", None),
                document_number(matched),
                older.digest,
            )

            if not basis:
                continue

            fingerprint = (
                f"{current.document_id}:"
                f"{matched.document_id}:"
                f"{basis}:"
                f"{normalize(getattr(current_data, 'supplier_name', None))}:"
                f"{normalize_number(document_number(current))}"
            )

            result.append(
                DuplicateFlag(
                    id=uuid5(
                        NAMESPACE_URL,
                        fingerprint,
                    ),
                    document_id=current.document_id,
                    matched_document_id=matched.document_id,
                    matched_file_name=matched.file_name,
                    basis=basis,
                )
            )

    return result