"""Conservative adapter for AI-02-N mail classifier; never posts financial data."""
import logging
import sys
from hashlib import sha256
from pathlib import Path


logger = logging.getLogger(__name__)


def unknown_classifier(message, attachment):
    return None


def model_prediction(message, attachment):
    root = str(Path(__file__).resolve().parents[3])
    if root not in sys.path:
        sys.path.insert(0, root)
    from ai.intelligence.mail.classifier import classify
    from ai.intelligence.mail.parser import Attachment, Message

    item = Attachment(attachment.filename, attachment.mime_type,
                      len(attachment.content), sha256(attachment.content).hexdigest())
    # Body is not available in the current email contract. No invented text.
    source = Message(message.rfc_message_id, message.subject, message.sender,
                     message.received_at.isoformat(), None, [], '', [item])
    return classify(source)


class MailClassifierAdapter:
    def __init__(self, predict=model_prediction):
        self.predict = predict

    def __call__(self, message, attachment):
        # Message-level predictions cannot disambiguate multiple attachments.
        if len(message.attachments) != 1:
            return None
        try:
            result = self.predict(message, attachment)
            if (result.get('decision') != 'AUTO' or result.get('flags')
                    or result.get('embedded_instructions')
                    or not 0.90 <= float(result.get('confidence', 0)) <= 1):
                return None
            return {'INVOICE': 'INVOICE', 'PURCHASE_ORDER': 'PO'}.get(result.get('label'))
        except Exception as exc:
            logger.warning('Mail classifier unavailable: %s', type(exc).__name__)
            return None


def configured_classifier():
    # Keep metadata-only predictions opt-in until validated by the AI owner.
    return unknown_classifier
