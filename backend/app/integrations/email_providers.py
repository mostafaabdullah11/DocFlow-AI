
"""Read-only provider adapters."""

import base64
import binascii
import json

from datetime import datetime, timezone

from email import policy
from email.parser import BytesParser

from email.utils import (
    getaddresses,
    parsedate_to_datetime,
)

from html.parser import HTMLParser

from typing import Protocol

from urllib.parse import quote, urlsplit

from app.schemas.email_contracts import (
    MAX_ATTACHMENT_BYTES,
    MAX_BODY_CHARS,
    MAX_MESSAGE_BYTES,
    EmailAttachment,
    EmailMessage,
    EmailPage,
    EmailProviderError,
    validate_request,
)


class ReadTransport(Protocol):

    def get(
        self,
        url: str,
        *,
        params: dict | None = None,
    ) -> dict:

        ...


def decode_data(
    value: str,
    *,
    maximum: int,
) -> bytes:

    if len(value) > (
        ((maximum + 2) // 3) * 4 + 4
    ):

        raise EmailProviderError(
            "CONTENT_TOO_LARGE"
        )

    try:

        result = base64.b64decode(
            value + "=" * (-len(value) % 4),
            altchars=b"-_",
            validate=True,
        )

    except (ValueError, binascii.Error):

        raise EmailProviderError(
            "INVALID_PROVIDER_CONTENT"
        ) from None

    if len(result) > maximum:

        raise EmailProviderError(
            "CONTENT_TOO_LARGE"
        )

    return result


class PlainHTML(HTMLParser):

    def __init__(self):

        super().__init__(
            convert_charrefs=True
        )

        self.parts = []

        self.hidden = 0

        self.length = 0

    def handle_starttag(self, tag, attrs):

        if tag in {
            "script",
            "style",
            "template",
        }:

            self.hidden += 1

        elif tag in {
            "p",
            "div",
            "br",
            "tr",
        }:

            self.handle_data("\n")

    def handle_endtag(self, tag):

        if tag in {
            "script",
            "style",
            "template",
        } and self.hidden:

            self.hidden -= 1

        elif tag in {
            "p",
            "div",
            "tr",
        }:

            self.handle_data("\n")

    def handle_data(self, data):

        if (
            not self.hidden
            and self.length < MAX_BODY_CHARS
        ):

            data = data[
                :MAX_BODY_CHARS - self.length
            ]

            self.parts.append(data)

            self.length += len(data)


def plain_body(
    value,
    content_type="text",
):

    if not isinstance(value, str):

        return ""

    if content_type.lower() not in {
        "html",
        "text/html",
    }:

        return value[:MAX_BODY_CHARS]

    parser = PlainHTML()

    try:

        parser.feed(
            value[:MAX_BODY_CHARS * 4]
        )

        parser.close()

    except ValueError:

        return ""

    return "".join(parser.parts)


def mime_body(msg):

    part = msg.get_body(
        preferencelist=(
            "plain",
            "html",
        )
    )

    if part is None or part.get_filename():

        return ""

    content = (
        part.get_payload(decode=True)
        or b""
    )

    try:

        value = content.decode(
            part.get_content_charset()
            or "utf-8",
            "replace",
        )

    except LookupError:

        value = content.decode(
            "utf-8",
            "replace",
        )

    return plain_body(
        value,
        part.get_content_type(),
    )


def parse_mime(
    raw: bytes,
    provider_id: str,
    thread_id: str,
    received_at: datetime,
) -> EmailMessage:

    if len(raw) > MAX_MESSAGE_BYTES:

        raise EmailProviderError(
            "CONTENT_TOO_LARGE"
        )

    msg = BytesParser(
        policy=policy.default
    ).parsebytes(raw)

    attachments = []

    for index, part in enumerate(msg.walk()):

        if (
            part.is_multipart()
            or not part.get_filename()
        ):

            continue

        content = (
            part.get_payload(decode=True)
            or b""
        )

        if len(content) <= MAX_ATTACHMENT_BYTES:

            attachments.append(
                EmailAttachment(
                    str(index),
                    part.get_filename(),
                    part.get_content_type(),
                    content,
                )
            )

    return EmailMessage(

        provider_id,

        thread_id,

        received_at,

        str(msg.get("subject", "")),

        str(msg.get("from", "")),

        tuple(
            address
            for _, address in getaddresses(
                msg.get_all("to", [])
            )
        ),

        (
            str(msg.get("message-id"))
            if msg.get("message-id")
            else None
        ),

        tuple(attachments),

        mime_body(msg),

        (
            str(msg.get("in-reply-to"))
            if msg.get("in-reply-to")
            else None
        ),

        tuple(
            str(
                msg.get("references", "")
            ).split()[:100]
        ),
    )


class GmailProvider:

    BASE = (
        "https://gmail.googleapis.com"
        "/gmail/v1/users/me"
    )

    SCOPES = (
        "https://www.googleapis.com/auth/gmail.readonly",
    )

    def __init__(
        self,
        transport: ReadTransport,
    ):

        self.transport = transport

    def fetch_page(
        self,
        *,
        since: datetime,
        cursor: str | None,
        limit: int,
    ) -> EmailPage:

        validate_request(
            since,
            limit,
        )

        state = (
            json.loads(cursor)
            if cursor
            else {}
        )

        params = {
            "maxResults": limit,
            "labelIds": "INBOX",
            "q": (
                f"after:{int(since.timestamp()) - 1}"
            ),
        }

        if state.get("page"):

            params["pageToken"] = state["page"]

        page = self.transport.get(
            self.BASE + "/messages",
            params=params,
        )

        messages = []

        for entry in page.get("messages", []):

            mid = str(entry["id"])

            item = self.transport.get(
                self.BASE
                + "/messages/"
                + quote(mid, safe=""),

                params={
                    "format": "raw",
                },
            )

            received = datetime.fromtimestamp(
                int(item["internalDate"]) / 1000,
                timezone.utc,
            )

            if received >= since:

                messages.append(
                    parse_mime(
                        decode_data(
                            item["raw"],
                            maximum=MAX_MESSAGE_BYTES,
                        ),
                        mid,
                        str(item["threadId"]),
                        received,
                    )
                )

        next_page = page.get(
            "nextPageToken"
        )

        return EmailPage(
            tuple(messages),

            (
                json.dumps(
                    {"page": next_page}
                )
                if next_page
                else None
            ),

            bool(next_page),
        )


class GraphProvider:

    BASE = (
        "https://graph.microsoft.com"
        "/v1.0/me/mailFolders/inbox/messages"
    )

    SCOPES = ("Mail.Read",)

    def __init__(
        self,
        transport: ReadTransport,
    ):

        self.transport = transport

    @staticmethod
    def safe_link(url: str) -> str:

        parts = urlsplit(url)

        if (
            parts.scheme != "https"

            or parts.netloc != "graph.microsoft.com"

            or not parts.path.startswith(
                "/v1.0/me/"
            )
        ):

            raise EmailProviderError(
                "INVALID_CURSOR"
            )

        return url

    def fetch_page(
        self,
        *,
        since: datetime,
        cursor: str | None,
        limit: int,
    ) -> EmailPage:

        validate_request(
            since,
            limit,
        )

        params = (
            None
            if cursor
            else {
                "$top": limit,

                "$filter": (
                    "receivedDateTime ge "
                    + since.astimezone(
                        timezone.utc
                    ).isoformat().replace(
                        "+00:00",
                        "Z",
                    )
                ),

                "$select": (
                    "id,conversationId,receivedDateTime,"
                    "subject,from,toRecipients,"
                    "internetMessageId,hasAttachments,body"
                ),
            }
        )

        page = self.transport.get(

            (
                self.safe_link(cursor)
                if cursor
                else self.BASE
            ),

            params=params,
        )

        messages = []

        for item in page.get("value", []):

            mid = str(item["id"])

            received = datetime.fromisoformat(
                item["receivedDateTime"].replace(
                    "Z",
                    "+00:00",
                )
            )

            if received < since:

                continue

            attachments = []

            link = (
                "https://graph.microsoft.com"
                "/v1.0/me/messages/"
                + quote(mid, safe="")
                + "/attachments"

                if item.get("hasAttachments")

                else None
            )

            pages = 0

            while link:

                pages += 1

                if pages > 20:

                    raise EmailProviderError(
                        "ATTACHMENT_PAGE_LIMIT"
                    )

                data = self.transport.get(
                    self.safe_link(link)
                )

                for att in data.get("value", []):

                    if (
                        att.get("@odata.type")
                        != "#microsoft.graph.fileAttachment"

                        or att.get("isInline")

                        or att.get("size", 0)
                        > MAX_ATTACHMENT_BYTES
                    ):

                        continue

                    attachments.append(
                        EmailAttachment(

                            str(att["id"]),

                            att.get(
                                "name",
                                "attachment",
                            ),

                            att.get(
                                "contentType",
                                "application/octet-stream",
                            ),

                            decode_data(
                                att["contentBytes"],
                                maximum=MAX_ATTACHMENT_BYTES,
                            ),
                        )
                    )

                link = data.get(
                    "@odata.nextLink"
                )

            messages.append(
                EmailMessage(

                    mid,

                    str(
                        item.get("conversationId")
                        or mid
                    ),

                    received,

                    item.get("subject") or "",

                    (
                        item.get("from") or {}
                    ).get(
                        "emailAddress",
                        {},
                    ).get(
                        "address",
                        "",
                    ),

                    tuple(
                        recipient.get(
                            "emailAddress",
                            {},
                        ).get(
                            "address",
                            "",
                        )

                        for recipient in item.get(
                            "toRecipients",
                            [],
                        )
                    ),

                    item.get("internetMessageId"),

                    tuple(attachments),

                    plain_body(

                        (
                            item.get("body") or {}
                        ).get("content"),

                        (
                            item.get("body") or {}
                        ).get(
                            "contentType",
                            "text",
                        ),
                    ),
                )
            )

        next_link = page.get(
            "@odata.nextLink"
        )

        return EmailPage(
            tuple(messages),

            (
                self.safe_link(next_link)
                if next_link
                else None
            ),

            bool(next_link),
        )


class AuthorizedIMAP(Protocol):

    def select(
        self,
        mailbox: str,
        readonly: bool = True,
    ):

        ...

    def uid(
        self,
        command: str,
        *args,
    ):

        ...

    def response(
        self,
        code: str,
    ):

        ...


class IMAPProvider:

    """
    Accepts an authorized TLS/XOAuth2 session.
    Never accepts ordinary mailbox passwords.
    """

    def __init__(
        self,
        client: AuthorizedIMAP,
    ):

        self.client = client

    def fetch_page(
        self,
        *,
        since: datetime,
        cursor: str | None,
        limit: int,
    ) -> EmailPage:

        validate_request(
            since,
            limit,
        )

        if self.client.select(
            "INBOX",
            readonly=True,
        )[0] != "OK":

            raise EmailProviderError(
                "MAILBOX_UNAVAILABLE",
                retryable=True,
            )

        validity = self.client.response(
            "UIDVALIDITY"
        )[1][0].decode()

        state = (
            json.loads(cursor)

            if cursor

            else {
                "validity": validity,
                "uid": 0,
            }
        )

        if state["validity"] != validity:

            raise EmailProviderError(
                "CURSOR_RESET_REQUIRED"
            )

        status, result = self.client.uid(
            "SEARCH",
            None,
            "SINCE",
            since.strftime("%d-%b-%Y"),
            "UID",
            f'{int(state["uid"]) + 1}:*',
        )

        if status != "OK":

            raise EmailProviderError(
                "SEARCH_FAILED",
                retryable=True,
            )

        uids = sorted({
            int(value)

            for value in result[0].split()

            if int(value) > int(state["uid"])
        })

        messages = []

        for uid in uids[:limit]:

            status, parts = self.client.uid(
                "FETCH",
                str(uid),
                "(RFC822.SIZE INTERNALDATE)",
            )

            if status != "OK":

                raise EmailProviderError(
                    "FETCH_FAILED",
                    retryable=True,
                )

            import re

            meta = b" ".join(

                part
                if isinstance(part, bytes)
                else part[0]

                for part in parts

                if part
            )

            size = re.search(
                rb"RFC822.SIZE (\d+)",
                meta,
            )

            date = re.search(
                rb'INTERNALDATE "([^"]+)"',
                meta,
            )

            if not size or not date:

                raise EmailProviderError(
                    "INVALID_PROVIDER_CONTENT"
                )

            received = parsedate_to_datetime(
                date[1].decode().replace(
                    "-",
                    " ",
                    2,
                )
            )

            if (
                int(size[1]) > MAX_MESSAGE_BYTES
                or received < since
            ):

                continue

            status, parts = self.client.uid(
                "FETCH",
                str(uid),
                "(BODY.PEEK[])",
            )

            if status != "OK":

                raise EmailProviderError(
                    "FETCH_FAILED",
                    retryable=True,
                )

            raw = next(
                (
                    part[1]
                    for part in parts
                    if isinstance(part, tuple)
                ),
                None,
            )

            if raw is None:

                raise EmailProviderError(
                    "INVALID_PROVIDER_CONTENT"
                )

            mid = f"{validity}:{uid}"

            messages.append(
                parse_mime(
                    raw,
                    mid,
                    mid,
                    received,
                )
            )

        last_uid = (

            uids[min(limit, len(uids)) - 1]

            if uids

            else int(state["uid"])
        )

        return EmailPage(
            tuple(messages),

            json.dumps({
                "validity": validity,
                "uid": last_uid,
            }),

            len(uids) > limit,
        )


class MockEmailProvider:

    def __init__(
        self,
        messages: tuple[EmailMessage, ...] = (),
    ):

        self.messages = messages

    def fetch_page(
        self,
        *,
        since: datetime,
        cursor: str | None,
        limit: int,
    ) -> EmailPage:

        validate_request(
            since,
            limit,
        )

        start = int(cursor or 0)

        eligible = tuple(
            message

            for message in self.messages

            if message.received_at >= since
        )

        end = min(
            start + limit,
            len(eligible),
        )

        return EmailPage(
            eligible[start:end],
            str(end),
            end < len(eligible),
        )
