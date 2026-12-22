
"""Database constraints and RLS for email-change challenges."""

from uuid import uuid4

from conftest import require_failure


INSERT = """
    INSERT INTO auth_email_change_challenges (
        id,
        company_id,
        user_id,
        new_email,
        binding_hash,
        code_hash,
        created_at,
        expires_at,
        attempts
    )

    VALUES (
        %s,
        %s,
        %s,
        %s,
        %s,
        %s,
        now(),
        now() + interval '10 minutes',
        %s
    )
"""


def values(company, user, attempts=0):

    return (
        uuid4(),
        company,
        user,
        "new@example.com",
        "a" * 64,
        "b" * 64,
        attempts,
    )


def test_email_change_tenant_isolation(db, tenants):

    db.execute(
        INSERT,
        values(
            tenants["a"],
            tenants["ua"],
        ),
    )

    db.execute(
        INSERT,
        values(
            tenants["b"],
            tenants["ub"],
        ),
    )

    db.execute(
        "SET LOCAL ROLE docflow_app"
    )

    db.execute(
        "SELECT set_config('app.company_id', %s, true)",
        (tenants["a"],),
    )

    assert db.execute(
        """
        SELECT user_id::text
        FROM auth_email_change_challenges

        WHERE user_id IN (%s, %s)
        """,
        (
            tenants["ua"],
            tenants["ub"],
        ),
    ).fetchall() == [
        (tenants["ua"],)
    ]

    assert db.execute(
        """
        UPDATE auth_email_change_challenges

        SET attempts=1

        WHERE user_id=%s
        """,
        (tenants["ub"],),
    ).rowcount == 0

    assert db.execute(
        """
        UPDATE auth_email_change_challenges

        SET attempts=1

        WHERE user_id=%s
        """,
        (tenants["ua"],),
    ).rowcount == 1


def test_email_change_constraints(db, tenants):

    a = tenants["a"]
    ua = tenants["ua"]
    ub = tenants["ub"]

    require_failure(
        db,
        INSERT,
        values(a, ub),
        "23503",
    )

    require_failure(
        db,
        INSERT,
        values(a, ua, attempts=6),
        "23514",
    )

    db.execute(
        INSERT,
        values(a, ua),
    )

    require_failure(
        db,
        INSERT,
        values(a, ua),
        "23505",
    )


def test_email_change_readonly_denied(db, tenants):

    db.execute(
        INSERT,
        values(
            tenants["a"],
            tenants["ua"],
        ),
    )

    db.execute(
        "SET LOCAL ROLE docflow_readonly"
    )

    db.execute(
        "SELECT set_config('app.company_id', %s, true)",
        (tenants["a"],),
    )

    require_failure(
        db,
        "SELECT code_hash FROM auth_email_change_challenges",
        (),
        "42501",
    )
