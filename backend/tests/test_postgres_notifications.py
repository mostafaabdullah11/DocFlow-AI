
"""Exercise existing notification handlers against an isolated PostgreSQL DB."""

from uuid import uuid4

import pytest

from fastapi import HTTPException, Response

from sqlalchemy import text

from test_postgres_workspace import pg_environment  # noqa: F401


def test_notification_read_state_and_isolation(
    pg_environment,
    monkeypatch,
):

    from app.api import live_business as api

    factory = pg_environment["factory"]

    monkeypatch.setattr(
        api,
        "get_session_factory",
        lambda: factory,
    )

    actor = pg_environment["admin_a"]

    outsider = pg_environment["admin_b"]

    colleague = pg_environment[
        "auth_repository"
    ].create_employee(
        actor.company_id,
        "Notification Test User",
        f"{uuid4().hex}@example.org",
        "integration-test-password-hash",
    )

    older, newer, same_company, other_company = (
        uuid4() for _ in range(4)
    )

    with factory.begin() as session:

        for identifier, user, age in (
            (older, actor, 120),
            (newer, actor, 60),
            (same_company, colleague, 0),
            (other_company, outsider, 0),
        ):

            session.execute(
                text("""
                    INSERT INTO notifications (
                        id,
                        company_id,
                        user_id,
                        event_code,
                        title,
                        body,
                        created_at
                    )

                    VALUES (
                        :id,
                        :company,
                        :user,
                        'N9',
                        'Test alert',
                        'Test body',
                        clock_timestamp()
                            - :age * interval '1 second'
                    )
                """),
                {
                    "id": identifier,
                    "company": user.company_id,
                    "user": user.id,
                    "age": age,
                },
            )

    def unread(user):

        return api.unread_count(
            user,
            Response(),
        )["unread"]

    def read_time(identifier):

        with api.scoped(actor) as session:

            return session.execute(
                text("""
                    SELECT read_at

                    FROM notifications

                    WHERE company_id=:company
                      AND user_id=:user
                      AND id=:id
                """),
                {
                    "company": actor.company_id,
                    "user": actor.id,
                    "id": identifier,
                },
            ).scalar_one()

    first = api.notifications(
        actor,
        Response(),
        page=1,
        size=1,
    )

    second = api.notifications(
        actor,
        Response(),
        page=2,
        size=1,
    )

    assert first["total"] == 2

    assert first["unread"] == 2

    assert first["items"][0]["id"] == str(newer)

    assert second["items"][0]["id"] == str(older)

    for identifier in (
        same_company,
        other_company,
    ):

        with pytest.raises(HTTPException) as exc:

            api.mark_read(
                identifier,
                actor,
                Response(),
            )

        assert exc.value.status_code == 404

    assert api.mark_read(
        newer,
        actor,
        Response(),
    ) == {
        "ok": True,
    }

    saved = read_time(newer)

    assert saved is not None

    assert unread(actor) == 1

    assert api.mark_read(
        newer,
        actor,
        Response(),
    ) == {
        "ok": True,
    }

    assert read_time(newer) == saved

    reloaded = api.notifications(
        actor,
        Response(),
        unread_only=True,
        page=1,
        size=20,
    )

    assert [
        item["id"]
        for item in reloaded["items"]
    ] == [
        str(older)
    ]

    assert api.mark_all(
        actor,
        Response(),
    ) == {
        "updated": 1,
    }

    assert api.mark_all(
        actor,
        Response(),
    ) == {
        "updated": 0,
    }

    assert unread(actor) == 0

    assert read_time(newer) == saved

    assert unread(colleague) == 1

    assert unread(outsider) == 1


def test_security_notification_ignores_disabled_preference(
    pg_environment,
    monkeypatch,
):

    from app.api import live_business as api

    from app.core.release_support import notify_user

    factory = pg_environment["factory"]

    monkeypatch.setattr(
        api,
        "get_session_factory",
        lambda: factory,
    )

    actor = pg_environment["admin_a"]

    params = {
        "company": actor.company_id,
        "user": actor.id,
    }

    with api.scoped(actor) as session:

        for code in ("N9", "N10"):

            session.execute(
                text("""
                    INSERT INTO user_notification_preferences (
                        company_id,
                        user_id,
                        event_code,
                        in_app_enabled
                    )

                    VALUES (
                        :company,
                        :user,
                        :code,
                        false
                    )

                    ON CONFLICT (
                        company_id,
                        user_id,
                        event_code
                    )

                    DO UPDATE SET in_app_enabled=false
                """),
                {
                    **params,
                    "code": code,
                },
            )

        notify_user(
            session,
            actor.company_id,
            actor.id,
            "N9",
            "password_changed",
        )

        notify_user(
            session,
            actor.company_id,
            actor.id,
            "N10",
            "role_changed",
        )

    result = api.notifications(
        actor,
        Response(),
        page=1,
        size=20,
    )

    assert result["total"] == 1

    assert result["unread"] == 1

    assert result["items"][0]["code"] == "N9"

    assert result["items"][0]["title"] == (
        "Password changed"
    )
