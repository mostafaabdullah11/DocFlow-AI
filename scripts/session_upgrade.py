
from pathlib import Path
import argparse
import difflib


ROOT = Path(__file__).resolve().parent.parent

def replace(source, old, new):

    if source.count(old) != 1:
        raise ValueError(
            f"Expected exactly one match: {old[:100]!r}"
        )

    return source.replace(old, new, 1)


def security(s):

    s = replace(
        s,
        '    session_id: UUID | str | None = None,\n) -> str:',
        '    session_id: UUID | str | None = None,\n'
        '    *,\n'
        '    expires_at: datetime | None = None,\n'
        ') -> str:'
    )

    s = replace(
        s,
        '''        duration = timedelta(
            minutes=settings.ACCESS_TOKEN_MINUTES
        )

        if session_id is None:

            raise ValueError(
                "A persistent session is required."
            )''',
        '''        if session_id is None or expires_at is None:
            raise ValueError("A persistent session and expiry are required.")
        if expires_at.utcoffset() is None:
            raise ValueError("Expiry must be timezone-aware.")
        if not now < expires_at <= now + timedelta(days=7):
            raise ValueError("Invalid persistent session expiry.")'''
    )

    s = replace(
        s,
        '''        duration = timedelta(
            hours=settings.JWT_EXPIRATION_HOURS
        )''',
        '''        if expires_at is not None:
            raise ValueError("Explicit expiry is only for persistent sessions.")
        expires_at = now + timedelta(hours=settings.JWT_EXPIRATION_HOURS)'''
    )

    return replace(
        s,
        '"exp": now + duration,',
        '"exp": expires_at,'
    )


def persistent(s):

    s = replace(
        s,
        'IDLE_TIMEOUT = timedelta(minutes=30)\n'
        'ABSOLUTE_TIMEOUT = timedelta(hours=8)',
        'SESSION_LIFETIME = timedelta(days=7)'
    )

    s = replace(
        s,
        'def put_cookies(response, refresh, csrf=None):\n'
        '    secure = get_settings().secure_cookies',
        '''def put_cookies(response, refresh, csrf=None, *, expires_at=None):
    secure = get_settings().secure_cookies
    if expires_at is None:
        if get_settings().AUTH_STORAGE == "postgres":
            raise ValueError("Persistent cookies require a session expiry.")
        lifetime = {"max_age": get_settings().SESSION_ABSOLUTE_HOURS * 3600}
    else:
        lifetime = {"expires": expires_at}'''
    )

    cookie_setting = (
        '        max_age=get_settings()'
        '.SESSION_ABSOLUTE_HOURS * 3600,'
    )

    if s.count(cookie_setting) != 2:
        raise ValueError("Unexpected cookie configuration.")

    s = s.replace(
        cookie_setting,
        '        **lifetime,'
    )

    s = replace(
        s,
        '    previous_hash=None,\n):',
        '    previous_hash=None,\n'
        '    idle_expires_at=None,\n):'
    )

    s = replace(
        s,
        '''        or timestamp + timedelta(hours=get_settings().SESSION_ABSOLUTE_HOURS)
    )

    if absolute <= timestamp:''',
        '''        or timestamp.replace(microsecond=0) + SESSION_LIFETIME
    )
    idle = min(idle_expires_at or absolute, absolute)

    if idle <= timestamp:'''
    )

    s = replace(
        s,
        '''            "idle": min(
                timestamp + timedelta(minutes=get_settings().SESSION_IDLE_MINUTES),
                absolute,
            ),''',
        '''            "idle": idle,'''
    )

    s = replace(
        s,
        '        session_id=family_id,\n    )',
        '        session_id=family_id,\n'
        '        expires_at=absolute,\n    )'
    )

    s = replace(
        s,
        '''        "user": user_response(user),
    }


def revoke_family''',
        '''        "user": user_response(user),
    }, absolute


def revoke_family'''
    )

    s = replace(
        s,
        '''                    last_used_at=:timestamp,
                    idle_expires_at=LEAST(
                        :idle,
                        absolute_expires_at
                    )''',
        '''                    last_used_at=GREATEST(last_used_at, :timestamp)'''
    )

    s = replace(
        s,
        '                "idle": timestamp + timedelta(minutes=get_settings().SESSION_IDLE_MINUTES),\n',
        ''
    )

    s = replace(
        s,
        '''                previous_hash=(
                    stored["refresh_token_hash"]
                ),''',
        '''                previous_hash=(
                    stored["refresh_token_hash"]
                ),
                idle_expires_at=stored["idle_expires_at"],'''
    )

    s = replace(
        s,
        '''    refresh, payload = result

    put_cookies(
        response,
        refresh,
        csrf=csrf,
    )''',
        '''    refresh, payload, expires_at = result

    put_cookies(response, refresh, csrf=csrf, expires_at=expires_at)'''
    )

    s = replace(
        s,
        '''        refresh, payload = result

        put_cookies(response, refresh)''',
        '''        refresh, payload, expires_at = result

        put_cookies(response, refresh, expires_at=expires_at)'''
    )

    s = replace(
        s,
        '            refresh, payload = successful_login(',
        '            refresh, payload, expires_at = successful_login('
    )

    s = replace(
        s,
        '            result = refresh, payload\n',
        '            result = refresh, payload, expires_at\n'
    )

    s = replace(
        s,
        '''    refresh, payload = result

    put_cookies(response, refresh)''',
        '''    refresh, payload, expires_at = result

    put_cookies(response, refresh, expires_at=expires_at)'''
    )

    s += '''


def revoke_other_sessions(user, current_family, request):

    if current_family is None:
        raise AuthenticationError("Persistent session required.")

    with transaction(user.company_id) as session:

        current = user_row(
            session,
            user.company_id,
            user.id
        )

        require_active(current)

        params = {
            "company": user.company_id,
            "user": user.id,
            "current": current_family
        }

        valid = session.execute(text("""
            SELECT EXISTS (
                SELECT 1 FROM user_sessions
                WHERE company_id=:company
                  AND user_id=:user
                  AND family_id=:current
                  AND revoked_at IS NULL
                  AND idle_expires_at>clock_timestamp()
                  AND absolute_expires_at>clock_timestamp()
            )
        """), params).scalar_one()

        if not valid:
            raise AuthenticationError(
                "Session expired or revoked."
            )

        session.execute(
            text("""
                UPDATE user_sessions
                SET revoked_at=clock_timestamp(),
                    revoked_reason='user_revoked_other'
                WHERE company_id=:company
                  AND user_id=:user
                  AND family_id<>:current
                  AND revoked_at IS NULL
            """),
            params,
        )

        audit(
            session,
            current,
            request,
            "auth.other_sessions_revoked"
        )
'''

    return s


def api(s):

    s = replace(
        s,
        '@router.get(\n    "/me",',
        '@router.get("/session", response_model=CurrentUserResponse)\n'
        '@router.get(\n    "/me",'
    )

    return replace(
        s,
        '@router.delete(\n    "/sessions/{session_id}",',
        '''@router.post("/sessions/revoke-others", status_code=204)
def revoke_other_sessions(
    request: Request,
    response: Response,
    token: BearerTokenDep,
    service: AuthServiceDep,
):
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
    "/sessions/{session_id}",'''
    )


def notifications(s):

    s = replace(
        s,
        '@router.post("/notifications/{notification_id}/read")',
        '@router.patch("/notifications/{notification_id}/read")\n'
        '@router.post("/notifications/{notification_id}/read")'
    )

    return replace(
        s,
        '@router.post("/notifications/read-all")',
        '@router.patch("/notifications/read-all")\n'
        '@router.post("/notifications/read-all")'
    )


def tests(s):

    s = replace(
        s,
        '            {"access_token": "new"},\n        )',
        '            {"access_token": "new"},\n'
        '            stored["absolute_expires_at"],\n'
        '        )'
    )

    s = replace(
        s,
        '''            "rotated-token",
            csrf="csrf",
        )''',
        '''            "rotated-token",
            csrf="csrf",
            expires_at=stored["absolute_expires_at"],
        )'''
    )

    return replace(
        s,
        '''        assert issued.call_args.kwargs["family_id"] == family''',
        '''        assert issued.call_args.kwargs["family_id"] == family
        assert issued.call_args.kwargs["absolute_expires_at"] == stored["absolute_expires_at"]
        assert issued.call_args.kwargs["idle_expires_at"] == stored["idle_expires_at"]'''
    )


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--apply",
        action="store_true"
    )

    parser.add_argument(
        "--root",
        type=Path,
        default=ROOT
    )

    args = parser.parse_args()

    changes = {
        "backend/app/core/security.py": security,
        "backend/app/services/persistent_auth.py": persistent,
        "backend/app/api/auth.py": api,
        "backend/app/api/live_business.py": notifications,
        "backend/tests/test_backend_release_batch.py": tests,
    }

    staged = {}

    for name, transform in changes.items():

        path = args.root / name

        original = path.read_text(
            encoding="utf-8"
        )

        updated = transform(original)

        compile(updated, name, "exec")

        staged[path] = (
            original,
            updated
        )

    if args.apply:

        for path, (_, updated) in staged.items():

            path.write_text(
                updated,
                encoding="utf-8"
            )

        print(
            f"Updated {len(staged)} files. "
            "Syntax validation passed."
        )

    else:

        for path, (original, updated) in staged.items():

            print(
                "".join(
                    difflib.unified_diff(
                        original.splitlines(True),
                        updated.splitlines(True),
                        fromfile=str(path),
                        tofile=str(path)
                    )
                )
            )

        print("Preview only. No files modified.")


if __name__ == "__main__":
    main()
