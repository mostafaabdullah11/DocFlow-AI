"""Staged registration; reuse existing password, email and MFA authentication."""

from typing import Literal

from fastapi import HTTPException
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    field_validator,
)

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.exceptions import (
    AuthenticationError,
    ResourceConflictError,
)

from app.services import email_verification as email_gate


class RegistrationConsent(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    terms_version: str = Field(
        min_length=1,
        max_length=80,
    )

    privacy_version: str = Field(
        min_length=1,
        max_length=80,
    )

    accepted: StrictBool

    @field_validator("accepted")
    @classmethod
    def require_acceptance(cls, value):

        if not value:
            raise ValueError(
                "Both policies must be accepted."
            )

        return value


class LegalDocument(BaseModel):

    kind: Literal["terms", "privacy"]
    version: str
    content: str


def current_documents(session):

    rows = session.execute(
        text("""
            SELECT kind, version, content
            FROM legal_documents
            WHERE is_current
            ORDER BY kind
        """)
    ).mappings().all()

    documents = {
        row["kind"]: LegalDocument(**row)
        for row in rows
    }

    if set(documents) != {"terms", "privacy"}:

        raise HTTPException(
            503,
            "Legal documents are not configured.",
        )

    return documents


def check_consent(consent, documents):

    if consent is None or not consent.accepted:

        raise HTTPException(
            422,
            "Accept the terms and privacy policy.",
        )

    if (
        consent.terms_version
        != documents["terms"].version

        or consent.privacy_version
        != documents["privacy"].version
    ):

        raise HTTPException(
            409,
            "Legal documents changed. Read them again.",
        )


def pending(user):

    return bool(
        user.get("registration_pending")
        or user.get("company_registration_pending")
    )


def require_session_ready(user):

    if pending(user):

        raise AuthenticationError(
            "Company registration is incomplete."
        )


def setup_allowed(user, settings):

    return not pending(user) or (
        email_gate.enabled(settings)

        and user.get("registration_pending")

        and user.get("company_registration_pending")

        and user["role"] == "OWNER"
    )


def require_setup_allowed(user, settings):

    if not setup_allowed(user, settings):

        raise AuthenticationError(
            "Company registration is incomplete."
        )


def register(body, request, live):

    settings = live.get_settings()

    email_gate.configuration(settings)
    live.encryption()

    email = str(body.email).strip().lower()

    duplicate = False
    result = None

    try:

        with live.transaction() as session:

            live.check_ip_limit(session, request)

            live.lock_key(
                session,
                f"auth-email:{email}",
            )

            documents = current_documents(session)

            check_consent(
                body.consent,
                documents,
            )

            existing = session.execute(
                text("""
                    SELECT id
                    FROM auth_find_user_by_email(:email)
                """),
                {"email": email},
            ).scalar_one_or_none()

            if existing is not None:

                live.record_attempt(
                    session,
                    request,
                    email,
                    False,
                )

                duplicate = True

            else:

                ids = session.execute(
                    text("""
                        SELECT company_id, owner_id

                        FROM auth_register_company(
                            :name,
                            :email,
                            :full_name,
                            :password_hash
                        )
                    """),
                    {
                        "name": body.company_name,
                        "email": email,
                        "full_name": body.admin_full_name,

                        "password_hash": live.hash_password(
                            body.password.get_secret_value()
                        ),
                    },
                ).mappings().one()

                company = ids["company_id"]
                owner = ids["owner_id"]

                live.tenant(
                    session,
                    company,
                )

                params = {
                    "company": company,
                    "user": owner,
                }

                company_changed = session.execute(
                    text("""
                        UPDATE companies

                        SET registration_pending=TRUE

                        WHERE id=:company
                    """),
                    params,
                ).rowcount

                user_changed = session.execute(
                    text("""
                        UPDATE users

                        SET registration_pending=TRUE

                        WHERE company_id=:company
                          AND id=:user
                    """),
                    params,
                ).rowcount

                if (
                    company_changed != 1
                    or user_changed != 1
                ):

                    raise AuthenticationError(
                        "Registration could not be completed."
                    )

                for document in documents.values():

                    session.execute(
                        text("""
                            INSERT INTO user_consents (
                                company_id,
                                user_id,
                                kind,
                                version
                            )
                            VALUES (
                                :company,
                                :user,
                                :kind,
                                :version
                            )
                        """),
                        {
                            **params,
                            "kind": document.kind,
                            "version": document.version,
                        },
                    )

                user = live.user_row(
                    session,
                    company,
                    owner,
                )

                if user is None or not pending(user):

                    raise AuthenticationError(
                        "Registration state is invalid."
                    )

                require_setup_allowed(
                    user,
                    settings,
                )

                live.record_attempt(
                    session,
                    request,
                    email,
                    True,
                )

                live.audit(
                    session,
                    user,
                    request,
                    "auth.registration_pending",
                )

                result = {
                    "company": {
                        "id": company,
                        "name": body.company_name,
                    },

                    "admin_user": live.user_response(user),

                    "registration_status": (
                        "PENDING_VERIFICATION"
                    ),
                }

    except IntegrityError as exc:

        if getattr(
            exc.orig,
            "sqlstate",
            None,
        ) == "23505":

            raise ResourceConflictError(
                "Email address is already registered."
            ) from None

        raise

    if duplicate:

        raise ResourceConflictError(
            "Email address is already registered."
        )

    return result


def activate_after_mfa(
    session,
    user,
    request,
    settings,
    audit,
):

    """Activate only after successful MFA in the token transaction."""

    if not pending(user):
        return user

    require_setup_allowed(
        user,
        settings,
    )

    if (
        not email_gate.is_verified(user)
        or not user["mfa_enabled"]
    ):

        raise AuthenticationError(
            "Registration verification is incomplete."
        )

    params = {
        "company": user["company_id"],
        "user": user["id"],
    }

    kinds = set(
        session.execute(
            text("""
                SELECT DISTINCT kind

                FROM user_consents

                WHERE company_id=:company
                  AND user_id=:user
            """),
            params,
        ).scalars().all()
    )

    if kinds != {"terms", "privacy"}:

        raise AuthenticationError(
            "Required legal consent is missing."
        )

    changed = session.execute(
        text("""
            UPDATE companies

            SET
                registration_pending=FALSE,
                registration_activated_at=clock_timestamp()

            WHERE id=:company
              AND registration_pending
        """),
        params,
    ).rowcount

    if changed != 1:

        raise AuthenticationError(
            "Company registration state changed."
        )

    changed = session.execute(
        text("""
            UPDATE users

            SET registration_pending=FALSE

            WHERE company_id=:company
              AND id=:user
              AND registration_pending
        """),
        params,
    ).rowcount

    if changed != 1:

        raise AuthenticationError(
            "Account registration state changed."
        )

    audit(
        session,
        user,
        request,
        "auth.registration_activated",
    )

    return dict(
        user,
        registration_pending=False,
        company_registration_pending=False,
    )