
import json
import logging
from unittest.mock import patch

from app.core.observability import (
    SafeJSONFormatter,
    record_connector_cleanup_failure,
)


def test_cleanup_warning_is_structured():
    with patch("app.core.observability.logging.getLogger") as logger:
        record_connector_cleanup_failure()

    logger.assert_called_once_with("docflow.connectors")

    logger.return_value.warning.assert_called_once_with(
        "connector_cleanup_failed",
        extra={"safe_event": "connector_cleanup_failed"},
    )


def test_cleanup_log_does_not_expose_credentials():
    record = logging.LogRecord(
        "docflow.connectors",
        logging.WARNING,
        "",
        0,
        "PRIVATE_TEST_TOKEN",
        (),
        None,
    )

    record.safe_event = "connector_cleanup_failed"
    record.exc_text = "PRIVATE_TEST_EXCEPTION"

    result = SafeJSONFormatter().format(record)

    assert json.loads(result)["event"] == "connector_cleanup_failed"
    assert "PRIVATE_TEST" not in result
