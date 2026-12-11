from datetime import (
    datetime,
    timedelta,
    timezone,
)

from decimal import Decimal

import pytest

from app.integrations.eta_connector import (
    EtaConnector,
    EtaError,
    normalize,
)


class Transport:

    def __init__(self, pages):

        self.pages = iter(pages)
        self.calls = []

    def get(self, url, *, params=None):

        self.calls.append(
            (url, params)
        )

        return next(self.pages)


def page(
    cursor,
    uid="ABC123",
):

    return {
        "result": [
            {
                "uuid": uid,
                "typeName": "i",
                "status": "Valid",
                "total": "500.25",
            }
        ],
        "metadata": {
            "continuationToken": cursor
        },
    }


def test_pagination_and_normalization():

    transport = Transport([
        page("next"),
        page("EndofResultSet", "DEF456"),
    ])

    connector = EtaConnector(
        transport,
        sandbox=True,
    )

    end = datetime.now(timezone.utc)

    records, more = connector.search(
        end - timedelta(days=1),
        end,
        "Received",
    )

    assert not more
    assert len(records) == 2

    assert (
        records[0].reported_total
        == Decimal("500.25")
    )

    assert records[0].reported_currency == "EGP"

    assert (
        transport.calls[1][1]["continuationToken"]
        == "next"
    )

    assert (
        transport.calls[0][1]["direction"]
        == "Received"
    )

    assert all(
        url.endswith("/search")
        for url, _ in transport.calls
    )


def test_repeated_cursor_rejected():

    connector = EtaConnector(
        Transport([
            page("same"),
            page("same"),
        ]),
        sandbox=True,
    )

    end = datetime.now(timezone.utc)

    with pytest.raises(
        EtaError,
        match="INVALID_PROVIDER_CURSOR",
    ):

        connector.search(
            end - timedelta(days=1),
            end,
            "Sent",
        )


def test_boundaries():

    transport = Transport([])

    connector = EtaConnector(
        transport,
        sandbox=True,
    )

    end = datetime.now(timezone.utc)

    with pytest.raises(
        EtaError,
        match="INVALID_WINDOW",
    ):

        connector.search(
            end - timedelta(days=31),
            end,
            "Received",
        )

    with pytest.raises(
        EtaError,
        match="INVALID_IDENTIFIER",
    ):

        connector.get_document("../cancel")

    assert not transport.calls


def test_invalid_amount_and_unsupported_type():

    assert normalize({
        "typeName": "d"
    }) is None

    with pytest.raises(
        EtaError,
        match="INVALID_PROVIDER_DATA",
    ):

        normalize({
            "typeName": "i",
            "uuid": "ABC",
            "status": "Valid",
            "total": "NaN",
        })