from typing import Annotated, Literal
from uuid import UUID


from fastapi import (
    APIRouter,
    Cookie,
    Depends,
    Header,
    HTTPException,
    Request,
    Response,
    status,
)

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, StrictBool

from app.core.config import get_settings
from app.core.dependencies import BearerTokenDep
from app.core.permissions import get_permissions

from app.core.security import (
    create_access_token,
    decode_access_token,
    is_platform_jwt,
)

from app.repositories.auth_repository import (
    FakeAuthRepository,
    get_fake_auth_repository,
)

from app.repositories.postgres_auth_repository import (
    PostgresAuthRepository,
)

from app.schemas.auth import (
    CompanyRegisterRequest,
    CompanyRegistrationResponse,
    CurrentUserResponse,
    LoginRequest,
    PlatformCurrentUserResponse,
    PlatformTokenResponse,
    TokenResponse,
    MFACodeRequest,
    MFASetupResponse,
    MFAStatusResponse,
)

from app.services.auth_service import (
    AuthRepository,
    AuthService,
)

from app.services.session_service import (
    InMemorySessionService,
)

from app.services.mfa_service import (
    InMemoryMFAService,
    MFAError,
)

from app.services import persistent_auth as live
from app.services import platform_auth
from app.services import email_verification as email_gate
from app.services import registration as registration_flow
from app.services import trusted_devices as trusted
from app.services import step_up


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)

_dev_sessions = InMemorySessionService()
_dev_mfa = InMemoryMFAService()

_REFRESH_COOKIE = "docflow_refresh"
_CSRF_COOKIE = "docflow_csrf"


def persistent():
    return (
        get_settings().AUTH_STORAGE == "postgres"
    )


def _require_dev_sessions():
    settings = get_settings()

    if (
        settings.AUTH_STORAGE != "memory"
        or settings.is_production
    ):
        raise HTTPException(
            503,
            "This development-only operation is unavailable.",
        )


def _put_session_cookies(
    response,
    refresh_token,
):
    live.put_cookies(
        response,
        refresh_token,
    )


def _clear_session_cookies(response):
    live.clear_cookies(response)


def _validate_csrf(cookie, header):
    live.check_csrf(cookie, header)


FakeAuthRepositoryDep = Annotated[
    FakeAuthRepository,
    Depends(get_fake_auth_repository),
]


def get_auth_repository(
    fake_repository: FakeAuthRepositoryDep,
) -> AuthRepository:

    settings = get_settings()

    if (
        settings.is_production
        and settings.AUTH_STORAGE != "postgres"
    ):
        raise RuntimeError(
            "Production authentication requires PostgreSQL."
        )

    if persistent():
        return PostgresAuthRepository()

    return fake_repository


AuthRepositoryDep = Annotated[
    AuthRepository,
    Depends(get_auth_repository),
]


def get_auth_service(
    repository: AuthRepositoryDep,
) -> AuthService:

    return AuthService(
        repository=repository
    )


AuthServiceDep = Annotated[
    AuthService,
    Depends(get_auth_service),
]


class LoginChallenge(BaseModel):
    mfa_required: bool = True
    challenge_token: str
    enrollment_required: bool = False
    secret: str | None = None
    otpauth_uri: str | None = None
    account_scope: Literal["platform"] | None = None
    recovery_allowed: bool | None = None


class SessionTokenResponse(TokenResponse):
    recovery_codes: list[str] | None = None


class VerifyMFARequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    trust_device: StrictBool = False

    challenge_token: str = Field(
        min_length=20,
        max_length=300,
    )

    code: str = Field(
        min_length=6,
        max_length=64,
    )

    email: EmailStr | None = None


class SensitiveMFARequest(BaseModel):
    code: str = Field(
        pattern=r"^[0-9]{6}$",
    )

    password: SecretStr | None = None


class RegistrationRequest(CompanyRegisterRequest):
    consent: registration_flow.RegistrationConsent | None = None


class PendingRegistrationResponse(CompanyRegistrationResponse):
    registration_status: Literal["PENDING_VERIFICATION"]


@router.get("/registration-options")
def registration_options(response: Response):
    response.headers["Cache-Control"] = "no-store"
    enabled = platform_auth.public_registration_allowed()
    gated = email_gate.enabled(get_settings())
    documents = []
    if gated and enabled:
        with live.transaction() as session:
            documents = list(registration_flow.current_documents(session).values())
    return {
        "enabled": enabled,
        "email_verification_required": gated,
        "documents": documents,
    }


@router.get(
    "/legal/documents",
    response_model=list[registration_flow.LegalDocument],
)
def get_legal_documents(response: Response):

    if not email_gate.enabled(get_settings()):

        raise HTTPException(
            503,
            "Staged registration is unavailable.",
        )

    with live.transaction() as session:

        documents = registration_flow.current_documents(session)

    response.headers["Cache-Control"] = "no-store"

    return list(documents.values())


@router.post(
    "/register-company",
    response_model=PendingRegistrationResponse | CompanyRegistrationResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_company(
    request: RegistrationRequest,
    service: AuthServiceDep,
    http_request: Request,
):

    if not platform_auth.public_registration_allowed():
        raise HTTPException(
            403,
            "Public company registration is currently disabled.",
        )

    if platform_auth.find_platform_identity(str(request.email)) is not None:
        from app.core.exceptions import ResourceConflictError

        raise ResourceConflictError(
            message="Email address is already registered."
        )

    if email_gate.enabled(get_settings()):

        return registration_flow.register(
            request,
            http_request,
            live,
        )

    if request.consent is not None:

        raise HTTPException(
            503,
            "Staged registration is unavailable.",
        )

    return service.register_company(
        request=request
    )


@router.post(
    "/login",
    response_model=SessionTokenResponse | PlatformTokenResponse | email_gate.EmailChallenge | LoginChallenge,
    response_model_exclude_none=True,
)
def login(
    body: LoginRequest,
    service: AuthServiceDep,
    request: Request,
    response: Response,
):
    if platform_auth.find_platform_identity(str(body.email)) is not None:
        return platform_auth.password_login(
            body,
            request,
            response,
        )

    if persistent():

        return live.password_login(
            body,
            request,
            response,
        )

    _require_dev_sessions()

    user = service.authenticate_credentials(body)

    if user.must_change_password:

        raise HTTPException(
            403,
            "Password change required before login.",
        )

    if _dev_mfa.enabled(user.id):

        response.headers[
            "Cache-Control"
        ] = "no-store"

        return LoginChallenge(
            challenge_token=(
                _dev_mfa.create_challenge(
                    user.id,
                    user.company_id,
                )
            ),
        )

    result = service.token_for_user(user)

    refresh, _ = _dev_sessions.issue(
        user.id,
        user.company_id,
    )

    _put_session_cookies(
        response,
        refresh,
    )

    return result.model_dump()


@router.post(
    "/email/verify",
    response_model=LoginChallenge,
    response_model_exclude_none=True,
)
def verify_email(
    body: email_gate.VerifyEmailRequest,
    request: Request,
    response: Response,
):
    return email_gate.confirm(
        body,
        request,
        response,
    )


@router.get(
    "/session",
    response_model=CurrentUserResponse | PlatformCurrentUserResponse,
)
@router.get(
    "/me",
    response_model=CurrentUserResponse | PlatformCurrentUserResponse,
)
def get_current_user(
    token: BearerTokenDep,
    service: AuthServiceDep,
    response: Response,
):
    if is_platform_jwt(token):
        platform_user, _ = platform_auth.get_current_platform_user(token)
        response.headers["Cache-Control"] = "private, no-store"
        return platform_auth.to_platform_current_user_response(platform_user)

    user = service.get_current_user(
        token=token,
    )

    response.headers[
        "Cache-Control"
    ] = "private, no-store"

    return CurrentUserResponse(
        **user.model_dump(),
        permissions=get_permissions(
            user.role
        ),
    )


@router.post(
    "/refresh",
    response_model=SessionTokenResponse | PlatformTokenResponse,
    response_model_exclude_none=True,
)
def refresh_session(
    request: Request,
    response: Response,
    service: AuthServiceDep,

    refresh_token: Annotated[
        str | None,
        Cookie(alias=_REFRESH_COOKIE),
    ] = None,

    csrf_cookie: Annotated[
        str | None,
        Cookie(alias=_CSRF_COOKIE),
    ] = None,

    csrf_header: Annotated[
        str | None,
        Header(alias="X-CSRF-Token"),
    ] = None,
):
    _validate_csrf(
        csrf_cookie,
        csrf_header,
    )

    if not refresh_token:

        raise HTTPException(
            401,
            "Refresh session missing.",
        )

    if platform_auth.is_platform_opaque_token(refresh_token):
        return platform_auth.refresh_session(
            request,
            response,
            refresh_token,
            csrf_cookie,
        )

    if persistent():

        return live.refresh_session(
            request,
            response,
            refresh_token,
            csrf_cookie,
        )

    _require_dev_sessions()

    rotated, session = _dev_sessions.rotate(
        refresh_token
    )

    user = service.repository.find_user_by_id(
        session.user_id
    )

    if (
        user is None
        or not user.is_active
        or user.must_change_password
        or user.company_id != session.company_id
    ):
        _dev_sessions.revoke(rotated)

        raise HTTPException(
            401,
            "Refresh session is no longer valid.",
        )

    live.put_cookies(
        response,
        rotated,
        csrf=csrf_cookie,
    )

    return service.token_for_user(
        user
    ).model_dump()


@router.post(
    "/logout",
    status_code=204,
)
def logout_session(
    request: Request,
    response: Response,

    refresh_token: Annotated[
        str | None,
        Cookie(alias=_REFRESH_COOKIE),
    ] = None,

    csrf_cookie: Annotated[
        str | None,
        Cookie(alias=_CSRF_COOKIE),
    ] = None,

    csrf_header: Annotated[
        str | None,
        Header(alias="X-CSRF-Token"),
    ] = None,
):
    _validate_csrf(
        csrf_cookie,
        csrf_header,
    )

    if platform_auth.is_platform_opaque_token(refresh_token):
        platform_auth.logout_session(
            request,
            response,
            refresh_token,
        )
        return

    if persistent():

        live.logout_session(
            request,
            response,
            refresh_token,
        )

        return

    _require_dev_sessions()

    if refresh_token:

        _dev_sessions.revoke(
            refresh_token
        )

    _clear_session_cookies(response)


@router.post(
    "/logout-all",
    status_code=204,
)
def logout_all(
    request: Request,
    response: Response,
    token: BearerTokenDep,
    service: AuthServiceDep,
):
    if is_platform_jwt(token):
        platform_auth.logout_all_sessions(
            token,
            request,
            response,
        )
        return

    user = service.get_current_user_record(
        token
    )

    if persistent():

        live.logout_all(
            user,
            request,
            response,
        )

    else:

        _require_dev_sessions()

        _dev_sessions.revoke_user(
            user.id
        )

        _clear_session_cookies(response)


@router.get("/sessions")
def sessions(
    token: BearerTokenDep,
    service: AuthServiceDep,
    response: Response,
):
    if is_platform_jwt(token):
        response.headers["Cache-Control"] = "private, no-store"
        return {"items": platform_auth.list_platform_sessions(token)}

    if not persistent():

        raise HTTPException(
            503,
            "Persistent sessions are unavailable in memory mode.",
        )

    user = service.get_current_user_record(
        token
    )

    claims = decode_access_token(token)

    response.headers[
        "Cache-Control"
    ] = "private, no-store"

    return {
        "items": live.list_sessions(
            user,
            claims.session_id,
        )
    }


@router.post("/sessions/revoke-others", status_code=204)
def revoke_other_sessions(
    request: Request,
    response: Response,
    token: BearerTokenDep,
    service: AuthServiceDep,
):
    if is_platform_jwt(token):
        platform_auth.revoke_other_platform_sessions(token, request)
        response.headers["Cache-Control"] = "no-store"
        return

    if not persistent():
        raise HTTPException(
            503,
            "Persistent sessions are unavailable."
        )

    user = service.get_current_user_record(token)
    claims = decode_access_token(token)

    live.revoke_other_sessions(
        user,
        claims.session_id,
        request
    )

    response.headers["Cache-Control"] = "no-store"


@router.delete(
    "/sessions/{session_id}",
    status_code=204,
)
def delete_session(
    session_id: UUID,
    request: Request,
    response: Response,
    token: BearerTokenDep,
    service: AuthServiceDep,
):
    if is_platform_jwt(token):
        revoked_current = platform_auth.revoke_platform_session(
            token,
            session_id,
            request,
        )
        if revoked_current:
            _clear_session_cookies(response)
        return

    if not persistent():

        raise HTTPException(
            503,
            "Persistent sessions are unavailable.",
        )

    user = service.get_current_user_record(
        token
    )

    claims = decode_access_token(token)

    live.revoke_session(
        user,
        session_id,
        request,
    )

    if claims.session_id == session_id:

        _clear_session_cookies(response)


@router.get("/devices")
def list_trusted_devices(
    request: Request,
    response: Response,
    token: BearerTokenDep,
    service: AuthServiceDep,
):
    if not persistent() or not trusted.enabled(get_settings()):
        raise HTTPException(503, "Trusted devices are unavailable.")

    user = service.get_current_user_record(token)

    with live.transaction(user.company_id) as session:

        current = live.user_row(session, user.company_id, user.id)

        live.require_active(current)

        registration_flow.require_session_ready(current)

        email_gate.require_verified(current, get_settings())

        result = trusted.list_devices(session, current, request)

    response.headers["Cache-Control"] = "private, no-store"

    return {"items": result}


@router.delete("/devices/{device_id}", status_code=204)
def revoke_trusted_device(
    device_id: UUID,
    request: Request,
    response: Response,
    token: BearerTokenDep,
    service: AuthServiceDep,
):
    if not persistent() or not trusted.enabled(get_settings()):
        raise HTTPException(503, "Trusted devices are unavailable.")

    user = service.get_current_user_record(token)

    with live.transaction(user.company_id) as session:

        current = live.user_row(session, user.company_id, user.id)

        live.require_active(current)

        registration_flow.require_session_ready(current)

        email_gate.require_verified(current, get_settings())

        clear = trusted.revoke(session, current, device_id, request)

        live.audit(session, current, request, "auth.trusted_device_revoked")

    if clear:

        response.delete_cookie(
            trusted.COOKIE,
            path="/auth",
            httponly=True,
            secure=True,
            samesite="strict",
        )

    response.headers["Cache-Control"] = "no-store"


@router.get(
    "/mfa/status",
    response_model=MFAStatusResponse,
)
def mfa_status(
    token: BearerTokenDep,
    service: AuthServiceDep,
    response: Response,
):
    if is_platform_jwt(token):
        platform_auth.get_current_platform_user(token)
        response.headers["Cache-Control"] = "private, no-store"
        return MFAStatusResponse(enabled=True)

    user = service.get_current_user_record(
        token
    )

    response.headers[
        "Cache-Control"
    ] = "private, no-store"

    if persistent():

        with live.transaction(
            user.company_id
        ) as session:

            current = live.user_row(
                session,
                user.company_id,
                user.id,
            )

            live.require_active(current)

            return {
                "enabled": current["mfa_enabled"]
            }

    _require_dev_sessions()

    return MFAStatusResponse(
        enabled=_dev_mfa.enabled(
            user.id
        )
    )


@router.post(
    "/mfa/setup",
    response_model=MFASetupResponse,
)
def mfa_setup(
    request: Request,
    token: BearerTokenDep,
    service: AuthServiceDep,
    response: Response,
):
    user = service.get_current_user_record(
        token
    )

    response.headers[
        "Cache-Control"
    ] = "no-store"

    if persistent():

        return live.optional_setup(
            user,
            request,
        )

    _require_dev_sessions()

    try:
        secret, uri = _dev_mfa.begin_setup(
            user.id,
            user.email,
        )

    except MFAError as exc:

        raise HTTPException(
            400,
            str(exc),
        ) from exc

    return MFASetupResponse(
        secret=secret,
        otpauth_uri=uri,
    )


@router.post("/mfa/enable")
def mfa_enable(
    body: MFACodeRequest,
    request: Request,
    response: Response,
    token: BearerTokenDep,
    service: AuthServiceDep,
):
    user = service.get_current_user_record(
        token
    )

    if persistent():

        codes = live.optional_enable(
            user,
            body.code,
            request,
        )

        _clear_session_cookies(response)

        return {
            "recovery_codes": codes
        }

    _require_dev_sessions()

    try:
        _dev_mfa.finish_setup(
            user.id,
            body.code,
        )

        _dev_sessions.revoke_user(
            user.id
        )

    except MFAError as exc:

        raise HTTPException(
            400,
            str(exc),
        ) from exc

    return Response(status_code=204)


@router.post(
    "/mfa/disable",
    status_code=204,
)
def mfa_disable(
    body: SensitiveMFARequest,
    request: Request,
    response: Response,
    token: BearerTokenDep,
    service: AuthServiceDep,
):
    if is_platform_jwt(token):
        platform_auth.get_current_platform_user(token)
        raise HTTPException(
            403,
            "Mandatory platform MFA cannot be disabled.",
        )

    user = service.get_current_user_record(
        token
    )

    if persistent():

        if body.password is None:

            raise HTTPException(
                422,
                "Current password is required.",
            )

        live.sensitive_mfa_action(
            user,
            body.password.get_secret_value(),
            body.code,
            request,
            "disable",
        )

        _clear_session_cookies(response)

        return

    _require_dev_sessions()

    try:
        _dev_mfa.disable(
            user.id,
            body.code,
        )

        _dev_sessions.revoke_user(
            user.id
        )

    except MFAError as exc:

        raise HTTPException(
            400,
            str(exc),
        ) from exc


@router.post("/mfa/reset/setup")
def reset_mfa_setup(
    response: Response,
    token: BearerTokenDep,
):
    if not persistent() or not email_gate.enabled(get_settings()):
        raise HTTPException(
            503,
            "Staged MFA reset is unavailable.",
        )

    response.headers["Cache-Control"] = "no-store"

    return step_up.reset_setup(
        decode_access_token(token),
        live,
    )


@router.post("/mfa/reset")
def reset_mfa_confirm(
    body: step_up.ResetRequest,
    request: Request,
    response: Response,
    token: BearerTokenDep,
):
    if not persistent() or not email_gate.enabled(get_settings()):
        raise HTTPException(
            503,
            "Staged MFA reset is unavailable.",
        )

    codes = step_up.reset_confirm(
        decode_access_token(token),
        body,
        request,
        live,
    )

    _clear_session_cookies(response)

    response.delete_cookie(
        trusted.COOKIE,
        path="/auth",
        secure=True,
        httponly=True,
        samesite="strict",
    )

    response.headers["Cache-Control"] = "no-store"

    return {"recovery_codes": codes}


@router.post("/mfa/recovery/regenerate")
@router.post("/mfa/recovery-codes")
def regenerate_recovery_codes(
    body: SensitiveMFARequest,
    request: Request,
    response: Response,
    token: BearerTokenDep,
    service: AuthServiceDep,
):
    if is_platform_jwt(token):
        if body.password is None:
            raise HTTPException(
                422,
                "Current password is required.",
            )
        codes = platform_auth.regenerate_platform_recovery_codes(
            token,
            body.password.get_secret_value(),
            body.code,
            request,
            response,
        )
        return {"recovery_codes": codes}

    if not persistent():

        raise HTTPException(
            503,
            "Persistent MFA is required.",
        )

    if body.password is None:

        raise HTTPException(
            422,
            "Current password is required.",
        )

    user = service.get_current_user_record(
        token
    )

    result = live.sensitive_mfa_action(
        user,
        body.password.get_secret_value(),
        body.code,
        request,
        "recovery_codes",
    )

    _clear_session_cookies(response)

    return {
        "recovery_codes": result
    }


@router.post(
    "/login/mfa",
    response_model=SessionTokenResponse | PlatformTokenResponse,
    response_model_exclude_none=True,
)
@router.post(
    "/mfa/verify-login",
    response_model=SessionTokenResponse | PlatformTokenResponse,
    response_model_exclude_none=True,
)
def mfa_verify_login(
    body: VerifyMFARequest,
    request: Request,
    response: Response,
    service: AuthServiceDep,
):
    if platform_auth.is_platform_opaque_token(body.challenge_token):
        if body.email is None:
            raise HTTPException(422, "Platform MFA requires the sign-in email.")
        if body.trust_device:
            raise HTTPException(
                403,
                "Platform accounts require MFA on every login.",
            )
        return platform_auth.complete_challenge(
            body.challenge_token,
            body.code.strip(),
            request,
            response,
            expected_email=str(body.email) if body.email else None,
        )

    if body.trust_device and not trusted.enabled(get_settings()):
        raise HTTPException(503, "Trusted devices are unavailable.")

    if persistent():

        return live.complete_challenge(
            body.challenge_token,
            body.code.strip(),
            request,
            response,
            trust_device=body.trust_device,
            expected_email=str(body.email) if body.email else None,
        )

    _require_dev_sessions()

    if body.email is not None:
        with _dev_mfa._lock:
            pending = _dev_mfa._challenges.get(body.challenge_token)
        if pending is not None:
            pending_user = service.repository.find_user_by_id(pending.user_id)
            if (
                pending_user is not None
                and str(body.email).strip().lower()
                != pending_user.email.strip().lower()
            ):
                with _dev_mfa._lock:
                    ch = _dev_mfa._challenges.get(body.challenge_token)
                    if ch is not None:
                        ch.attempts += 1
                        if ch.attempts >= 5:
                            del _dev_mfa._challenges[body.challenge_token]
                raise HTTPException(
                    401,
                    "Invalid or expired verification code.",
                )

    try:

        user_id, company_id = (
            _dev_mfa.complete_challenge(
                body.challenge_token,
                body.code,
            )
        )

    except MFAError as exc:

        raise HTTPException(
            401,
            str(exc),
        ) from exc

    user = service.repository.find_user_by_id(
        user_id
    )

    if (
        user is None
        or not user.is_active
        or user.must_change_password
        or user.company_id != company_id
    ):

        raise HTTPException(
            401,
            "Authentication credentials are no longer valid.",
        )

    access = create_access_token(
        user_id=user.id,
        company_id=user.company_id,
        role=user.role.value,
    )

    refresh, _ = _dev_sessions.issue(
        user.id,
        user.company_id,
    )

    _put_session_cookies(
        response,
        refresh,
    )

    return {
        "access_token": access,
        "token_type": "bearer",
        "user": service._to_user_response(
            user
        ),
    }
