
import pytest
import psycopg

from conftest import unique


def expect_error(db, sql, params, expected_code):
    with pytest.raises(psycopg.Error) as exc:
        with db.transaction():
            db.execute(sql, params)

    assert exc.value.sqlstate == expected_code


def test_every_seed_company_has_one_owner(db, tenants):
    # Company A: first ADMIN was promoted to OWNER.
    role_a = db.execute(
        "SELECT role FROM users WHERE id = %s",
        (tenants["ua"],),
    ).fetchone()[0]

    assert role_a == "OWNER"

    # Company B initially has an EMPLOYEE only.
    role_b = db.execute(
        "SELECT role FROM users WHERE id = %s",
        (tenants["ub"],),
    ).fetchone()[0]

    assert role_b == "EMPLOYEE"

    # Adding the first ADMIN to Company B
    # should automatically promote them to OWNER.
    db.execute(
        """
        INSERT INTO users
            (company_id, email, full_name, password_hash, role)
        VALUES
            (%s, %s, 'B Admin', 'fake-test-only-hash', 'ADMIN')
        """,
        (tenants["b"], unique() + "@example.invalid"),
    )

    # Both companies must now have exactly one active OWNER.
    for company_id in (tenants["a"], tenants["b"]):
        count = db.execute(
            """
            SELECT COUNT(*)
            FROM users
            WHERE company_id = %s
              AND role = 'OWNER'
              AND is_active = TRUE
            """,
            (company_id,),
        ).fetchone()[0]

        assert count == 1


def test_second_active_owner_rejected(db, tenants):
    expect_error(
        db,
        """
        INSERT INTO users
            (company_id, email, full_name, password_hash, role)
        VALUES (%s, %s, 'Second Owner', 'hash', 'OWNER')
        """,
        (
            tenants["a"],
            unique() + "@example.invalid",
        ),
        "23505",
    )


def test_last_owner_cannot_be_deactivated(db, tenants):
    owner_id = db.execute(
        """
        SELECT id
        FROM users
        WHERE company_id = %s
          AND role = 'OWNER'
          AND is_active = TRUE
        LIMIT 1
        """,
        (tenants["a"],),
    ).fetchone()[0]

    with pytest.raises(psycopg.Error) as exc:
        with db.transaction():
            db.execute(
                "UPDATE users SET is_active = FALSE WHERE id = %s",
                (owner_id,),
            )

            db.execute(
                "SET CONSTRAINTS trg_db02_last_owner IMMEDIATE"
            )

    assert exc.value.sqlstate == "23514"


def test_manager_requires_approval_limit(db, tenants):
    expect_error(
        db,
        """
        INSERT INTO users
            (company_id, email, full_name, password_hash, role)
        VALUES (%s, %s, 'Test Manager', 'hash', 'MANAGER')
        """,
        (
            tenants["a"],
            unique() + "@example.invalid",
        ),
        "23514",
    )


def test_manager_cannot_have_negative_limit(db, tenants):
    expect_error(
        db,
        """
        INSERT INTO users
            (company_id, email, full_name,
             password_hash, role, approval_limit)
        VALUES (%s, %s, 'Test Manager',
                'hash', 'MANAGER', -100)
        """,
        (
            tenants["a"],
            unique() + "@example.invalid",
        ),
        "23514",
    )


def test_valid_manager_approval_limit(db, tenants):
    class RollbackTest(Exception):
        pass

    with pytest.raises(RollbackTest):
        with db.transaction():
            row = db.execute(
                """
                INSERT INTO users
                    (company_id, email, full_name,
                     password_hash, role, approval_limit)
                VALUES (%s, %s, 'Test Manager',
                        'hash', 'MANAGER', 10000)
                RETURNING role, approval_limit
                """,
                (
                    tenants["a"],
                    unique() + "@example.invalid",
                ),
            ).fetchone()

            assert row[0] == "MANAGER"
            assert row[1] == 10000

            # Roll back test data without changing other rows.
            raise RollbackTest
