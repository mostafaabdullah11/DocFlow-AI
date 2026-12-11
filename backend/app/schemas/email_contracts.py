
"""Provider-neutral, read-only email ingestion contracts."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024

MAX_MESSAGE_BYTES = 25 * 1024 * 1024

MAX_BODY_CHARS = 200_000


class EmailProviderError(RuntimeError):

    def __init__(
        self,
        category: str,
        *,
        retryable: bool = False,
    ):

        super().__init__(category)

        self.category = category

        self.retryable = retryable


@dataclass(frozen=True)
class EmailAttachment:

    provider_id: str

    filename: str

    mime_type: str

    content: bytes


@dataclass(frozen=True)
class EmailMessage:

    provider_id: str

    thread_id: str

    received_at: datetime

    subject: str = ""

    sender: str = ""

    recipients: tuple[str, ...] = ()

    rfc_message_id: str | None = None

    attachments: tuple[
        EmailAttachment, ...
    ] = ()

    body: str = ""

    in_reply_to: str | None = None

    references: tuple[str, ...] = ()


@dataclass(frozen=True)
class EmailPage:

    messages: tuple[EmailMessage, ...]

    next_cursor: str | None

    has_more: bool


class EmailProvider(Protocol):

    def fetch_page(
        self,
        *,
        since: datetime,
        cursor: str | None,
        limit: int,
    ) -> EmailPage:

        ...


def validate_request(
    since: datetime,
    limit: int,
) -> None:

    if (
        since.tzinfo is None
        or not 1 <= limit <= 50
    ):

        raise ValueError(
            "Timezone-aware start and page size "
            "1–50 required"
        )
