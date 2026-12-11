"""Read-only ETA transport.

Authentication belongs to the tenant credential provider.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
import re
from typing import Protocol


class EtaError(Exception):
    pass


class ReadTransport(Protocol):

    def get(
        self,
        url: str,
        *,
        params: dict | None = None,
    ) -> dict:
        ...


@dataclass(frozen=True)
class EtaRecord:

    official_uuid: str
    internal_id: str | None
    issuer_tax_id: str | None
    receiver_tax_id: str | None
    record_type: str
    external_status: str
    reported_currency: str
    reported_total: Decimal
    digest: str


def normalize(row: dict) -> EtaRecord | None:

    kind = str(
        row.get("typeName", "")
    ).lower()

    if kind not in {"i", "ii", "ei", "c", "ec"}:
        return None

    uid = str(
        row.get("uuid") or ""
    )

    status = str(
        row.get("status") or ""
    ).upper()

    if (
        not re.fullmatch(
            r"[A-Za-z0-9-]{1,128}",
            uid,
        )
        or status not in {
            "SUBMITTED",
            "VALID",
            "INVALID",
            "REJECTED",
            "CANCELLED",
        }
    ):
        raise EtaError("INVALID_PROVIDER_DATA")

    try:

        total = Decimal(
            str(row["total"])
        )

        if (
            not total.is_finite()
            or total < 0
            or total >= Decimal("1000000000000")
        ):
            raise ValueError

        total = total.quantize(
            Decimal("0.01")
        )

    except (
        KeyError,
        InvalidOperation,
        ValueError,
    ):
        raise EtaError(
            "INVALID_PROVIDER_DATA"
        ) from None

    def optional(key):

        value = row.get(key)

        if value is None:
            return None

        if (
            not isinstance(value, str)
            or len(value) > 256
        ):
            raise EtaError(
                "INVALID_PROVIDER_DATA"
            )

        return value.strip() or None

    digest = sha256(
        json.dumps(
            row,
            sort_keys=True,
            default=str,
            ensure_ascii=False,
        ).encode()
    ).hexdigest()

    return EtaRecord(
        official_uuid=uid,
        internal_id=optional("internalId"),
        issuer_tax_id=optional("issuerId"),
        receiver_tax_id=optional("receiverId"),
        record_type=(
            "CREDIT_NOTE"
            if kind in {"c", "ec"}
            else "INVOICE"
        ),
        external_status=status,
        reported_currency="EGP",
        reported_total=total,
        digest=digest,
    )


class InvoiceAuthorityConnector(Protocol):

    def search(
        self,
        start: datetime,
        end: datetime,
        direction: str,
        max_pages: int = 5,
    ) -> tuple[list[EtaRecord], bool]:
        ...


class EtaConnector:

    def __init__(
        self,
        transport: ReadTransport,
        *,
        sandbox: bool,
    ):

        self.transport = transport

        self.base = (
            "https://api.preprod.invoicing.eta.gov.eg"
            if sandbox
            else "https://api.invoicing.eta.gov.eg"
        ) + "/api/v1.0/documents"

    def search(
        self,
        start,
        end,
        direction,
        max_pages=5,
    ):

        if (
            start.tzinfo is None
            or end.tzinfo is None
            or end <= start
            or end - start > timedelta(days=30)
            or direction not in {"Sent", "Received"}
            or not 1 <= max_pages <= 5
        ):
            raise EtaError("INVALID_WINDOW")

        def utc(dt):

            return dt.astimezone(
                timezone.utc
            ).strftime("%Y-%m-%dT%H:%M:%S")

        params = {
            "submissionDateFrom": utc(start),
            "submissionDateTo": utc(end),
            "direction": direction,
            "pageSize": 50,
        }

        records = {}
        seen = set()

        for _ in range(max_pages):

            page = self.transport.get(
                self.base + "/search",
                params=dict(params),
            )

            try:

                items = page["result"]

                cursor = page[
                    "metadata"
                ]["continuationToken"]

            except (KeyError, TypeError):

                raise EtaError(
                    "INVALID_PROVIDER_DATA"
                ) from None

            if (
                not isinstance(items, list)
                or len(items) > 50
            ):
                raise EtaError(
                    "INVALID_PROVIDER_DATA"
                )

            for item in items:

                if not isinstance(item, dict):

                    raise EtaError(
                        "INVALID_PROVIDER_DATA"
                    )

                record = normalize(item)

                if record:

                    records[
                        record.official_uuid
                    ] = record

            if cursor == "EndofResultSet":

                return (
                    list(records.values()),
                    False,
                )

            if (
                not isinstance(cursor, str)
                or not cursor
                or cursor in seen
                or len(cursor) > 4096
            ):
                raise EtaError(
                    "INVALID_PROVIDER_CURSOR"
                )

            seen.add(cursor)

            params[
                "continuationToken"
            ] = cursor

        return list(records.values()), True

    def get_document(
        self,
        official_uuid: str,
        *,
        details: bool = True,
    ):

        if not re.fullmatch(
            r"[A-Za-z0-9-]{1,128}",
            official_uuid,
        ):

            raise EtaError("INVALID_IDENTIFIER")

        suffix = (
            "details"
            if details
            else "raw"
        )

        return self.transport.get(
            f"{self.base}/{official_uuid}/{suffix}"
        )