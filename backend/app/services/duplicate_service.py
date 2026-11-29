from uuid import NAMESPACE_URL, uuid5

from app.schemas.workspace import DuplicateFlag

from app.services.validation_service import (
    get_extracted_data,
)


def normalize(value) -> str:

    return " ".join(
        str(value or "").split()
    ).casefold()


def document_number(document) -> str:

    data = get_extracted_data(document)

    return (
        getattr(data, "invoice_number", None)
        or getattr(data, "po_number", None)
        or ""
    )


def detect_duplicates(
    entries,
) -> list[DuplicateFlag]:

    result: list[DuplicateFlag] = []

    # Python sorting is stable.
    # Preserve insertion order when timestamps are equal.
    # Do not use random UUIDs to determine upload order.

    ordered = sorted(
        entries,
        key=lambda entry: entry.document.created_at,
    )

    for index, newer in enumerate(ordered):

        current = newer.document

        if current.document_type != "INVOICE":
            continue

        current_data = get_extracted_data(current)

        current_supplier = normalize(
            getattr(
                current_data,
                "supplier_name",
                None,
            )
        )

        current_number = normalize(
            document_number(current)
        )

        for older in ordered[:index]:

            matched = older.document

            if matched.document_type != "INVOICE":
                continue

            if matched.company_id != current.company_id:
                continue

            matched_data = get_extracted_data(matched)

            matched_supplier = normalize(
                getattr(
                    matched_data,
                    "supplier_name",
                    None,
                )
            )

            matched_number = normalize(
                document_number(matched)
            )

            basis: list[str] = []

            if (
                current_supplier
                and current_number
                and current_supplier == matched_supplier
                and current_number == matched_number
            ):

                basis.append(
                    "SUPPLIER_AND_NUMBER"
                )

            if newer.digest == older.digest:

                basis.append(
                    "SAME_FILE_HASH"
                )

            if not basis:
                continue

            fingerprint = (
                f"{current.document_id}:"
                f"{matched.document_id}:"
                f"{basis}:"
                f"{current_supplier}:"
                f"{current_number}"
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