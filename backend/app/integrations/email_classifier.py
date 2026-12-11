
"""Content-aware email classification with conservative review policy."""

import logging
import os

from hashlib import sha256

from app.integrations.extended_sources import (
    document_text,
    load_ai_ingestion,
)


logger = logging.getLogger(__name__)

MAX_THREAD_MESSAGES = 10

MAX_BODY_CHARS = 20_000

MAX_ATTACHMENT_CHARS = 40_000


def unknown_classifier(message, attachment):
    return None


def attachment_text(attachment):

    try:

        return document_text(
            attachment.content,
            attachment.filename,
            attachment.mime_type,
            MAX_ATTACHMENT_CHARS,
        )

    except Exception as exc:

        logger.warning(
            "Attachment extraction unavailable: %s",
            type(exc).__name__,
        )

        return ""


def load_ai():

    load_ai_ingestion()

    from ai.intelligence.mail.classifier import classify

    from ai.intelligence.mail.parser import (
        Attachment,
        Message,
    )

    from ai.intelligence.mail.threads import relation

    return classify, Attachment, Message, relation


def make_ai_message(
    message,
    attachment,
    content,
    Attachment,
    Message,
):

    metadata = Attachment(
        attachment.filename,
        attachment.mime_type,
        len(attachment.content),
        sha256(attachment.content).hexdigest(),
    )

    return Message(
        message_id=message.rfc_message_id,
        subject=message.subject,
        sender=message.sender,
        date=message.received_at.isoformat(),
        in_reply_to=message.in_reply_to,
        references=list(message.references),
        body=(
            message.body[:MAX_BODY_CHARS]
            + "\n\n"
            + content[:MAX_ATTACHMENT_CHARS]
        ),
        attachments=[metadata],
        forwarded=message.subject.lower().startswith(
            ("fw:", "fwd:", "تحويل:", "إعادة توجيه:")
        ),
    )


def previous_ai_messages(
    earlier,
    Attachment,
    Message,
):

    result = []

    for row in earlier[-MAX_THREAD_MESSAGES:]:

        attachments = [
            Attachment(
                item["filename"],
                item["mime_type"],
                item["size"],
                item["sha256"],
            )
            for item in row.get("attachments", [])[:20]
        ]

        result.append(
            Message(
                message_id=row.get("rfc_message_id"),
                subject=row.get("subject") or "",
                sender=row.get("sender_address") or "",
                date=(
                    str(row["received_at"])
                    if row.get("received_at")
                    else None
                ),
                in_reply_to=row.get("rfc_in_reply_to"),
                references=list(
                    row.get("rfc_references") or []
                ),
                body=(
                    row.get("body") or ""
                )[:MAX_BODY_CHARS],
                attachments=attachments,
            )
        )

    return result


def model_prediction(
    message,
    attachment,
    earlier=None,
):

    classify, Attachment, Message, relation = load_ai()

    content = attachment_text(attachment)

    if not content.strip():

        return {
            "label": "UNKNOWN",
            "confidence": 0.0,
            "decision": "REVIEW_REQUIRED",
            "flags": [
                "ATTACHMENT_TEXT_UNAVAILABLE"
            ],
        }

    source = make_ai_message(
        message,
        attachment,
        content,
        Attachment,
        Message,
    )

    result = classify(source)

    previous = previous_ai_messages(
        earlier or [],
        Attachment,
        Message,
    )

    relationship = relation(
        source,
        previous,
    )

    result["thread_relation"] = relationship.get(
        "relation"
    )

    if relationship.get("relation") in {
        "REVISED",
        "FORWARDED_DUPLICATE",
    }:

        result["decision"] = "REVIEW_REQUIRED"

        result["flags"] = [
            *result.get("flags", []),
            relationship["relation"],
        ]

    return result


class MailClassifierAdapter:

    def __init__(
        self,
        predict=model_prediction,
    ):

        self.predict = predict

    def evaluate(
        self,
        message,
        attachment,
        earlier=None,
    ):

        if len(message.attachments) != 1:

            return {
                "label": "UNKNOWN",
                "decision": "REVIEW_REQUIRED",
                "confidence": 0.0,
                "flags": ["MULTIPLE_ATTACHMENTS"],
            }

        try:

            if self.predict is model_prediction:

                result = self.predict(
                    message,
                    attachment,
                    earlier,
                )

            else:

                result = self.predict(
                    message,
                    attachment,
                )

            confidence = float(
                result.get("confidence", 0)
            )

            if (
                result.get("decision") != "AUTO"
                or result.get("flags")
                or result.get("embedded_instructions")
                or not 0.90 <= confidence <= 1
            ):

                return {
                    **result,
                    "decision": "REVIEW_REQUIRED",
                }

            return result

        except Exception as exc:

            logger.warning(
                "Mail classification unavailable: %s",
                type(exc).__name__,
            )

            return {
                "label": "UNKNOWN",
                "confidence": 0.0,
                "decision": "REVIEW_REQUIRED",
                "flags": [
                    "CLASSIFICATION_UNAVAILABLE"
                ],
            }

    @staticmethod
    def document_kind(result):

        if result.get("decision") != "AUTO":
            return None

        return {
            "INVOICE": "INVOICE",
            "PURCHASE_ORDER": "PO",
        }.get(result.get("label"))

    def __call__(self, message, attachment):

        result = self.evaluate(
            message,
            attachment,
        )

        return self.document_kind(result)


def configured_classifier():

    enabled = os.getenv(
        "DOCFLOW_EMAIL_AI_CLASSIFICATION",
        "false",
    ).lower() == "true"

    return (
        MailClassifierAdapter()
        if enabled
        else unknown_classifier
    )
