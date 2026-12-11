"""Regression tests for tenant scope and request correlation."""

import json
import logging

from contextlib import contextmanager
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.observability import (
    ObservabilityMiddleware,
    SafeJSONFormatter,
)

from app.repositories.tenant_scope import (
    BoundTenantSessionFactory,
    tenant_repository_call,
    tenant_session,
)


def test_tenant_set_before_business_query():

    factory = MagicMock()

    session = (
        factory.begin
        .return_value
        .__enter__
        .return_value
    )

    company = uuid4()

    with tenant_session(
        factory,
        company,
    ) as scoped:

        assert scoped is session

        scoped.execute("business query")

    calls = session.execute.call_args_list

    assert str(calls[0].args[0]) == (
        "SET LOCAL ROLE docflow_app"
    )

    assert "set_config('app.company_id'" in str(
        calls[1].args[0]
    )

    assert calls[1].args[1] == {
        "company": str(company),
    }

    assert calls[2].args[0] == "business query"


def test_bound_factory_does_not_close_or_commit():

    session = MagicMock()

    factory = BoundTenantSessionFactory(
        session
    )

    with factory.begin() as first:

        with factory() as second:

            assert first is second is session

    session.close.assert_not_called()

    session.commit.assert_not_called()


def test_transaction_error_propagates():

    events = []

    class Factory:

        @contextmanager
        def begin(self):

            try:

                yield MagicMock()

            except RuntimeError:

                events.append("rollback")
                raise

    with pytest.raises(RuntimeError):

        with tenant_session(
            Factory(),
            uuid4(),
        ):

            raise RuntimeError(
                "business operation failed"
            )

    assert events == ["rollback"]


def test_repository_uses_scoped_session():

    company = uuid4()

    factory = MagicMock()

    session = (
        factory.begin
        .return_value
        .__enter__
        .return_value
    )

    class Repository:

        def __init__(self, sessions):
            self._sessions = sessions

        def sessions(self):
            return self._sessions

        def get(
            self,
            company_id,
            document_id,
        ):

            with self.sessions()() as scoped:

                assert scoped is session

                return (
                    company_id,
                    document_id,
                )

    document = uuid4()

    result = tenant_repository_call(
        Repository(factory),
        company,
        "get",
        document,
    )

    assert result == (
        company,
        document,
    )

    assert session.execute.call_count == 2


def test_http_request_id_is_generated_not_client_supplied(
    caplog,
):

    app = FastAPI()

    @app.get("/health")
    def health():

        return {
            "ok": True,
        }

    app.add_middleware(
        ObservabilityMiddleware,
        max_body_bytes=64,
    )

    with caplog.at_level(
        logging.INFO,
        logger="docflow.telemetry",
    ):

        response = TestClient(app).get(
            "/health",
            headers={
                "X-Request-ID": "secret-client-value",
            },
        )

    assert response.status_code == 200

    request_id = response.headers[
        "X-Request-ID"
    ]

    UUID(request_id)

    records = [
        record
        for record in caplog.records
        if getattr(
            record,
            "safe_event",
            None,
        ) == "http_request"
    ]

    payload = json.loads(
        SafeJSONFormatter().format(
            records[-1]
        )
    )

    assert payload["request_id"] == request_id

    assert "secret-client-value" not in json.dumps(
        payload
    )