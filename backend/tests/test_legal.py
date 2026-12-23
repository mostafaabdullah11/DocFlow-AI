
from contextlib import contextmanager
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import legal
from app.core.exceptions import register_exception_handlers


@pytest.fixture
def api(monkeypatch):

    session = MagicMock()

    params = {
        "company": uuid4(),
        "user": uuid4(),
    }

    timestamp = datetime.now(timezone.utc)

    documents = [
        {
            "kind": "privacy",
            "version": "p2",
            "content": "Privacy policy",
        },
        {
            "kind": "terms",
            "version": "t2",
            "content": "Terms",
        },
    ]

    accepted = {
        ("terms", "t1"): timestamp,
    }

    def execute(statement, values=None):

        sql = str(statement)

        result = MagicMock()

        if "INSERT INTO user_consents" in sql:

            assert values["company"] == params["company"]
            assert values["user"] == params["user"]

            assert "ON CONFLICT" in sql
            assert "DO NOTHING" in sql

            accepted.setdefault(
                (
                    values["kind"],
                    values["version"],
                ),
                timestamp,
            )

        elif "LEFT JOIN user_consents" in sql:

            assert values == params

            assert "c.company_id=:company" in sql
            assert "c.user_id=:user" in sql

            result.mappings.return_value.all.return_value = [
                {
                    "kind": doc["kind"],
                    "version": doc["version"],
                    "accepted_at": accepted.get(
                        (
                            doc["kind"],
                            doc["version"],
                        )
                    ),
                }

                for doc in documents
            ]

        elif "FROM legal_documents" in sql:

            result.mappings.return_value.all.return_value = documents

        else:

            pytest.fail(
                f"Unexpected query: {sql}"
            )

        return result

    session.execute.side_effect = execute

    @contextmanager
    def doc_scope():

        yield session

    @contextmanager
    def user_scope(token):

        assert token == "test-token"

        yield session, params

    monkeypatch.setattr(
        legal,
        "document_scope",
        doc_scope,
    )

    monkeypatch.setattr(
        legal,
        "consent_scope",
        user_scope,
    )

    app = FastAPI()

    register_exception_handlers(app)

    app.include_router(legal.router)

    with TestClient(app) as client:

        yield client, session, documents, accepted


HEADERS = {
    "Authorization": "Bearer test-token",
}

BODY = {
    "terms_version": "t2",
    "privacy_version": "p2",
    "accepted": True,
}


@pytest.mark.parametrize(
    "path,kind",
    [
        ("terms", "terms"),
        ("privacy-policy", "privacy"),
    ],
)
def test_public_documents(api, path, kind):

    client, _, _, _ = api

    response = client.get(
        f"/legal/{path}",
    )

    assert response.status_code == 200

    assert response.json()["kind"] == kind

    assert response.headers["cache-control"] == (
        "private, no-store"
    )


def test_consent_requires_authentication(api):

    client, session, _, _ = api

    assert client.get(
        "/legal/consent-status",
    ).status_code == 401

    assert client.post(
        "/legal/accept",
        json=BODY,
    ).status_code == 401

    session.execute.assert_not_called()


def test_current_status_and_repeat_acceptance(api):

    client, _, documents, accepted = api

    response = client.get(
        "/legal/consent-status",
        headers=HEADERS,
    )

    assert response.status_code == 200

    assert response.json()["acceptance_required"] is True

    assert all(
        not d["accepted"]
        for d in response.json()["documents"]
    )

    first = client.post(
        "/legal/accept",
        headers=HEADERS,
        json=BODY,
    )

    assert first.status_code == 200

    assert first.json()["acceptance_required"] is False

    assert all(
        d["accepted_at"]
        for d in first.json()["documents"]
    )

    before = accepted.copy()

    second = client.post(
        "/legal/accept",
        headers=HEADERS,
        json=BODY,
    )

    assert second.json() == first.json()

    assert accepted == before

    assert ("terms", "t1") in accepted

    assert client.get(
        "/legal/consent-status",
        headers=HEADERS,
    ).json() == first.json()

    documents[1]["version"] = "t3"

    result = client.get(
        "/legal/consent-status",
        headers=HEADERS,
    ).json()

    assert result["acceptance_required"] is True

    assert {
        d["kind"]: d["accepted"]
        for d in result["documents"]
    } == {
        "privacy": True,
        "terms": False,
    }


@pytest.mark.parametrize(
    "changes,code",
    [
        ({"accepted": False}, 422),
        ({"accepted": "true"}, 422),
        ({"terms_version": "t1"}, 409),
        ({"privacy_version": "p1"}, 409),
        ({"user_id": "another-user"}, 422),
    ],
)
def test_invalid_acceptance_does_not_write(
    api,
    changes,
    code,
):

    client, _, _, accepted = api

    before = accepted.copy()

    response = client.post(
        "/legal/accept",
        headers=HEADERS,
        json={
            **BODY,
            **changes,
        },
    )

    assert response.status_code == code

    assert accepted == before


def test_unpublished_documents_fail_closed(api):

    client, _, documents, accepted = api

    documents.pop()

    before = accepted.copy()

    assert client.get(
        "/legal/terms",
    ).status_code == 503

    assert client.get(
        "/legal/consent-status",
        headers=HEADERS,
    ).status_code == 503

    assert client.post(
        "/legal/accept",
        headers=HEADERS,
        json=BODY,
    ).status_code == 503

    assert accepted == before


def test_memory_mode_unavailable(monkeypatch):

    monkeypatch.setattr(
        legal,
        "get_settings",
        lambda: SimpleNamespace(
            AUTH_STORAGE="memory",
        ),
    )

    app = FastAPI()

    register_exception_handlers(app)

    app.include_router(legal.router)

    with TestClient(app) as client:

        assert client.get(
            "/legal/terms",
        ).status_code == 503

        assert client.get(
            "/legal/consent-status",
            headers=HEADERS,
        ).status_code == 503

        assert client.post(
            "/legal/accept",
            headers=HEADERS,
            json=BODY,
        ).status_code == 503
