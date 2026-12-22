from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from fastapi import HTTPException
from pydantic import ValidationError

from app.core.exceptions import AuthenticationError
from app.services import registration as reg


@pytest.fixture
def documents():

    return {
        "terms": reg.LegalDocument(
            kind="terms",
            version="v1",
            content="Test terms",
        ),

        "privacy": reg.LegalDocument(
            kind="privacy",
            version="v2",
            content="Test privacy",
        ),
    }


@pytest.mark.parametrize(
    "accepted",
    [False, "true", 1],
)
def test_acceptance_must_be_explicit_boolean(accepted):

    with pytest.raises(ValidationError):

        reg.RegistrationConsent(
            terms_version="v1",
            privacy_version="v2",
            accepted=accepted,
        )


def test_consent_matches_published_versions(documents):

    good = reg.RegistrationConsent(
        terms_version="v1",
        privacy_version="v2",
        accepted=True,
    )

    reg.check_consent(good, documents)

    with pytest.raises(HTTPException) as missing:

        reg.check_consent(None, documents)

    assert missing.value.status_code == 422

    with pytest.raises(HTTPException) as stale:

        reg.check_consent(
            good.model_copy(
                update={"privacy_version": "old"}
            ),
            documents,
        )

    assert stale.value.status_code == 409


def test_unpublished_documents_fail_closed():

    session = MagicMock()

    session.execute.return_value.mappings.return_value.all.return_value = []

    with pytest.raises(HTTPException) as error:

        reg.current_documents(session)

    assert error.value.status_code == 503


@pytest.fixture
def owner():

    return {
        "id": uuid4(),
        "company_id": uuid4(),
        "role": "OWNER",

        "registration_pending": True,
        "company_registration_pending": True,

        "email": "owner@example.com",

        "email_verified_at": True,
        "email_verified_address": "owner@example.com",

        "mfa_enabled": True,
    }


def test_pending_never_receives_session_even_when_flag_off(owner):

    with pytest.raises(AuthenticationError):

        reg.require_session_ready(owner)

    with pytest.raises(AuthenticationError):

        reg.require_setup_allowed(
            owner,
            SimpleNamespace(
                AUTH_EMAIL_VERIFICATION_REQUIRED=False
            ),
        )

    reg.require_setup_allowed(
        owner,
        SimpleNamespace(
            AUTH_EMAIL_VERIFICATION_REQUIRED=True
        ),
    )

    with pytest.raises(AuthenticationError):

        reg.require_setup_allowed(
            dict(owner, role="EMPLOYEE"),

            SimpleNamespace(
                AUTH_EMAIL_VERIFICATION_REQUIRED=True
            ),
        )

    reg.require_session_ready({})


@pytest.mark.parametrize(
    "changes",
    [
        {"email_verified_at": None},
        {"mfa_enabled": False},
    ],
)
def test_activation_rejects_incomplete_verification(
    owner,
    changes,
):

    live = MagicMock()

    live.get_settings.return_value = SimpleNamespace(
        AUTH_EMAIL_VERIFICATION_REQUIRED=True
    )

    session = MagicMock()

    with pytest.raises(AuthenticationError):

        reg.activate_after_mfa(
            session,
            dict(owner, **changes),
            None,
            live.get_settings(),
            live.audit,
        )

    session.execute.assert_not_called()


def test_activation_requires_both_consents(owner):

    live = MagicMock()

    live.get_settings.return_value = SimpleNamespace(
        AUTH_EMAIL_VERIFICATION_REQUIRED=True
    )

    session = MagicMock()

    session.execute.return_value.scalars.return_value.all.return_value = [
        "terms"
    ]

    with pytest.raises(AuthenticationError):

        reg.activate_after_mfa(
            session,
            owner,
            None,
            live.get_settings(),
            live.audit,
        )

    assert session.execute.call_count == 1


def test_activation_clears_both_pending_flags(owner):

    live = MagicMock()

    live.get_settings.return_value = SimpleNamespace(
        AUTH_EMAIL_VERIFICATION_REQUIRED=True
    )

    session = MagicMock()

    session.execute.return_value.scalars.return_value.all.return_value = [
        "terms",
        "privacy",
    ]

    session.execute.return_value.rowcount = 1

    updated = reg.activate_after_mfa(
        session,
        owner,
        None,
        live.get_settings(),
        live.audit,
    )

    reg.require_session_ready(updated)

    assert session.execute.call_count == 3

    live.audit.assert_called_once_with(
        session,
        owner,
        None,
        "auth.registration_activated",
    )


def test_registration_persists_both_versions_before_returning(
    owner,
    documents,
    monkeypatch,
):

    live = MagicMock()

    settings = SimpleNamespace(
        AUTH_EMAIL_VERIFICATION_REQUIRED=True
    )

    live.get_settings.return_value = settings

    monkeypatch.setattr(
        reg.email_gate,
        "configuration",
        lambda settings: b"x" * 32,
    )

    monkeypatch.setattr(
        reg,
        "current_documents",
        lambda session: documents,
    )

    session = (
        live.transaction.return_value
        .__enter__.return_value
    )

    session.execute.return_value.scalar_one_or_none.return_value = None

    session.execute.return_value.mappings.return_value.one.return_value = {
        "company_id": owner["company_id"],
        "owner_id": owner["id"],
    }

    session.execute.return_value.rowcount = 1

    live.user_row.return_value = owner

    body = SimpleNamespace(
        email=owner["email"],

        company_name="Test Co",
        admin_full_name="Test Owner",

        password=SimpleNamespace(
            get_secret_value=lambda: "test-password"
        ),

        consent=reg.RegistrationConsent(
            terms_version="v1",
            privacy_version="v2",
            accepted=True,
        ),
    )

    result = reg.register(
        body,
        None,
        live,
    )

    assert (
        result["registration_status"]
        == "PENDING_VERIFICATION"
    )

    assert "access_token" not in result

    records = [
        call.args[1]

        for call in session.execute.call_args_list

        if "INSERT INTO user_consents"
        in str(call.args[0])
    ]

    assert {
        (row["kind"], row["version"])
        for row in records
    } == {
        ("terms", "v1"),
        ("privacy", "v2"),
    }

    live.issue_session.assert_not_called()


def test_existing_account_cannot_be_re_registered(
    documents,
    monkeypatch,
):

    from app.core.exceptions import ResourceConflictError

    live = MagicMock()

    monkeypatch.setattr(
        reg.email_gate,
        "configuration",
        lambda settings: b"x" * 32,
    )

    monkeypatch.setattr(
        reg,
        "current_documents",
        lambda session: documents,
    )

    session = (
        live.transaction.return_value
        .__enter__.return_value
    )

    session.execute.return_value.scalar_one_or_none.return_value = uuid4()

    body = SimpleNamespace(
        email="owner@example.com",

        consent=reg.RegistrationConsent(
            terms_version="v1",
            privacy_version="v2",
            accepted=True,
        ),
    )

    with pytest.raises(ResourceConflictError):

        reg.register(
            body,
            None,
            live,
        )

    live.hash_password.assert_not_called()

    assert session.execute.call_count == 1