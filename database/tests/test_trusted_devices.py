"""Real PostgreSQL tests using the isolated test database."""

from uuid import uuid4

from conftest import require_failure


def add_device(db, company, user):

    device = str(uuid4())

    db.execute(
        """
        INSERT INTO auth_trusted_devices (
            id,
            company_id,
            user_id,
            token_hash,
            user_agent,
            ip_address,
            created_at,
            last_used_at,
            expires_at
        )

        VALUES (
            %s,
            %s,
            %s,
            %s,
            'test',
            '127.0.0.1',
            now(),
            now(),
            now()+interval '30 days'
        )
        """,
        (
            device,
            company,
            user,
            uuid4().hex + uuid4().hex,
        ),
    )

    return device


def test_device_scope_and_delete_permission(
    db,
    tenants,
):

    own = add_device(
        db,
        tenants["a"],
        tenants["ua"],
    )

    other = add_device(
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
        SELECT id::text

        FROM auth_trusted_devices

        WHERE id IN (%s,%s)
        """,
        (own, other),
    ).fetchall() == [(own,)]

    require_failure(
        db,

        """
        DELETE FROM auth_trusted_devices
        WHERE id=%s
        """,

        (own,),

        "42501",
    )

    assert db.execute(
        """
        UPDATE auth_trusted_devices

        SET revoked_at=now()

        WHERE id=%s
        """,
        (other,),
    ).rowcount == 0


def test_password_change_revokes_device(
    db,
    tenants,
):

    device = add_device(
        db,
        tenants["a"],
        tenants["ua"],
    )

    db.execute(
        """
        UPDATE users

        SET password_hash=%s

        WHERE id=%s
        """,
        (
            "new-test-only-hash",
            tenants["ua"],
        ),
    )

    assert db.execute(
        """
        SELECT revoked_at IS NOT NULL

        FROM auth_trusted_devices

        WHERE id=%s
        """,
        (device,),
    ).fetchone() == (True,)