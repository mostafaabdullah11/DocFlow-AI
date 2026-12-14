"""Profile avatar migration and tenant isolation on PostgreSQL."""

from conftest import require_failure


def add_avatar(
    db,
    company,
    user,
    data=b"test-avatar",
):

    db.execute(
        """
        INSERT INTO user_avatars (
            company_id,
            user_id,
            image_data
        )

        VALUES (%s, %s, %s)
        """,
        (company, user, data),
    )


def test_avatar_tenant_isolation(db, tenants):

    add_avatar(
        db,
        tenants["a"],
        tenants["ua"],
    )

    add_avatar(
        db,
        tenants["b"],
        tenants["ub"],
    )

    db.execute(
        "SET LOCAL ROLE docflow_app"
    )

    db.execute(
        """
        SELECT set_config(
            'app.company_id',
            %s,
            true
        )
        """,
        (tenants["a"],),
    )

    assert db.execute(
        """
        SELECT user_id::text
        FROM user_avatars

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
        DELETE FROM user_avatars
        WHERE user_id=%s
        """,
        (tenants["ub"],),
    ).rowcount == 0

    assert db.execute(
        """
        UPDATE user_avatars

        SET image_data=%s

        WHERE user_id=%s
        """,
        (
            b"changed",
            tenants["ub"],
        ),
    ).rowcount == 0

    assert db.execute(
        """
        DELETE FROM user_avatars
        WHERE user_id=%s
        """,
        (tenants["ua"],),
    ).rowcount == 1


def test_avatar_database_constraints(db, tenants):

    a = tenants["a"]
    ua = tenants["ua"]
    ub = tenants["ub"]

    sql = """
        INSERT INTO user_avatars (
            company_id,
            user_id,
            image_data
        )

        VALUES (%s, %s, %s)
    """

    require_failure(
        db,
        sql,
        (a, ub, b"test"),
        "23503",
    )

    require_failure(
        db,
        sql,
        (a, ua, b""),
        "23514",
    )

    require_failure(
        db,
        sql,
        (a, ua, b"x" * 2097153),
        "23514",
    )

    add_avatar(db, a, ua)

    require_failure(
        db,
        sql,
        (a, ua, b"duplicate"),
        "23505",
    )


def test_avatar_readonly_role_denied(db, tenants):

    add_avatar(
        db,
        tenants["a"],
        tenants["ua"],
    )

    db.execute(
        "SET LOCAL ROLE docflow_readonly"
    )

    db.execute(
        """
        SELECT set_config(
            'app.company_id',
            %s,
            true
        )
        """,
        (tenants["a"],),
    )

    require_failure(
        db,
        "SELECT image_data FROM user_avatars",
        (),
        "42501",
    )