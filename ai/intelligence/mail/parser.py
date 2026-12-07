"""Safe e-mail parsing (stdlib only). Bodies are text; HTML is stripped; no
link is followed, no attachment is opened here (attachments are listed with
their name, type, size and SHA-256 so the ingestion adapter can process them)."""
from __future__ import annotations

import hashlib
import html
import re
from dataclasses import dataclass, field
from email import policy
from email.parser import BytesParser

MAX_BODY_CHARS = 200_000
_TAG = re.compile(r"<[^>]+>")
_SUBJECT_PREFIX = re.compile(r"^\s*((re|fw|fwd|aw|tr|رد|إعادة توجيه|اعادة توجيه|تحويل)\s*[:：]\s*)+", re.IGNORECASE)
_FORWARD_MARKERS = ("---------- forwarded message", "begin forwarded message", "-----original message-----",
                    "رسالة معاد توجيهها", "الرسالة الأصلية")


@dataclass
class Attachment:
    filename: str
    content_type: str
    size: int
    sha256: str


@dataclass
class Message:
    message_id: str | None
    subject: str
    sender: str
    date: str | None
    in_reply_to: str | None
    references: list[str]
    body: str
    attachments: list[Attachment] = field(default_factory=list)
    forwarded: bool = False

    @property
    def thread_subject(self) -> str:
        return normalize_subject(self.subject)

    @property
    def text(self) -> str:
        names = " ".join(a.filename for a in self.attachments)
        return f"{self.subject}\n{names}\n{self.body}".strip()


def is_reply_subject(subject: str) -> bool:
    """True for "Re:", "Fwd:", "رد:" ... subjects (inherited from the thread)."""

    return bool(_SUBJECT_PREFIX.match(subject or ""))


def normalize_subject(subject: str) -> str:
    return _SUBJECT_PREFIX.sub("", subject or "").strip().lower()


def _html_to_text(value: str) -> str:
    value = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", value)
    value = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>", "\n", value)
    return html.unescape(_TAG.sub(" ", value))


def parse_message(raw: bytes | str) -> Message:
    """Parse a full RFC 822 message. Plain text without headers is accepted as a body."""

    if isinstance(raw, str):
        if not re.match(r"^[\w-]+:\s", raw or ""):
            return Message(None, "", "", None, None, [], (raw or "")[:MAX_BODY_CHARS],
                           forwarded=_is_forwarded("", raw or ""))
        raw = raw.encode("utf-8")
    msg = BytesParser(policy=policy.default).parsebytes(raw)
    plain, htmls, attachments = [], [], []
    for part in msg.walk() if msg.is_multipart() else [msg]:
        if part.is_multipart():
            continue
        disposition = (part.get_content_disposition() or "").lower()
        filename = part.get_filename()
        if disposition == "attachment" or filename:
            payload = part.get_payload(decode=True) or b""
            attachments.append(Attachment(filename or "attachment", part.get_content_type(), len(payload),
                                          hashlib.sha256(payload).hexdigest()))
            continue
        if part.get_content_maintype() != "text":
            continue
        payload = part.get_payload(decode=True) or b""
        charset = part.get_content_charset() or "utf-8"     # undeclared 8-bit text: UTF-8
        try:
            content = payload.decode(charset, "replace")
        except LookupError:
            content = payload.decode("utf-8", "replace")
        (htmls if part.get_content_type() == "text/html" else plain).append(content)
    body = "\n".join(plain) if plain else _html_to_text("\n".join(htmls))
    subject = str(msg.get("Subject", "") or "")
    refs = str(msg.get("References", "") or "").split()
    return Message(
        message_id=str(msg.get("Message-ID")) if msg.get("Message-ID") else None,
        subject=subject, sender=str(msg.get("From", "") or ""), date=str(msg.get("Date")) if msg.get("Date") else None,
        in_reply_to=str(msg.get("In-Reply-To")) if msg.get("In-Reply-To") else None, references=refs,
        body=body[:MAX_BODY_CHARS], attachments=attachments, forwarded=_is_forwarded(subject, body),
    )


def _is_forwarded(subject: str, body: str) -> bool:
    s = (subject or "").lower().lstrip()
    if s.startswith(("fw:", "fwd:", "tr:", "إعادة توجيه", "اعادة توجيه", "تحويل:")):
        return True
    low = (body or "").lower()
    return any(marker in low for marker in _FORWARD_MARKERS)
