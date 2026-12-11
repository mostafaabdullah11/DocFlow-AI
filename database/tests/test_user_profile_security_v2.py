
import hashlib

from conftest import require_failure, unique


def new_hash():
    return hashlib.sha256(unique().encode()).hexdigest()


def test_profile_defaults(db, tenants):
    row = db.execute(
        """
        SELECT full_name, theme_preference,
               mfa_enabled, failed_login_count,
               must_change_password, locked_until
        FROM users
        WHERE id = %s
        """,
        (tenants["ua"],),
    ).fetchone()

    assert row == (
        "A Tester", "SYSTEM", False, 0, False, None
    )


def test_profile_update(db, tenants):
    row = db.execute(
        """
        UPDATE users
        SET phone = '+201000000000',
            theme_preference = 'DARK',
            failed_login_count = 3,
            must_change_password = TRUE,
            locked_until = now() + interval '15 minutes'
        WHERE id = %s
        RETURNING phone, theme_preference,
                  failed_login_count,
                  must_change_password, locked_until
        """,
        (tenants["ua"],),
    ).fetchone()

    assert row[0] == "+201000000000"
    assert row[1] == "DARK"
    assert row[2] == 3
    assert row[3] is True
    assert row[4] is not None


def test_invalid_theme_rejected(db, tenants):
    require_failure(
        db,
        """
        UPDATE users
        SET theme_preference = 'NEON'
        WHERE id = %s
        """,
        (tenants["ua"],),
        "23514",
    )


def test_negative_failed_login_count_rejected(db, tenants):
    require_failure(
        db,
        """
        UPDATE users
        SET failed_login_count = -1
        WHERE id = %s
        """,
        (tenants["ua"],),
        "23514",
    )


def test_mfa_cannot_enable_without_enrollment(db, tenants):
    require_failure(
        db,
        """
        UPDATE users
        SET mfa_enabled = TRUE
        WHERE id = %s
        """,
        (tenants["ua"],),
        "23514",
    )


def test_mfa_can_enable_with_encrypted_secret(db, tenants):
    ciphertext_fixture = b"encrypted-test-fixture"

    row = db.execute(
        """
        UPDATE users
        SET mfa_secret_encrypted = %s,
            mfa_enrolled_at = now(),
            mfa_enabled = TRUE
        WHERE id = %s
        RETURNING mfa_enabled,
                  mfa_secret_encrypted,
                  mfa_enrolled_at
        """,
        (ciphertext_fixture, tenants["ua"]),
    ).fetchone()

    assert row[0] is True
    assert row[1] == ciphertext_fixture
    assert row[2] is not None


def test_recovery_code_can_be_marked_used(db, tenants):
    code_id = db.execute(
        """
        INSERT INTO user_recovery_codes
            (company_id, user_id, code_hash)
        VALUES (%s, %s, %s)
        RETURNING id
        """,
        (tenants["a"], tenants["ua"], new_hash()),
    ).fetchone()[0]

    row = db.execute(
        """
        UPDATE user_recovery_codes
        SET used_at = now()
        WHERE id = %s
        RETURNING used_at
        """,
        (code_id,),
    ).fetchone()

    assert row[0] is not None


def test_recovery_code_cross_tenant_fk_rejected(db, tenants):
    require_failure(
        db,
        """
        INSERT INTO user_recovery_codes
            (company_id, user_id, code_hash)
        VALUES (%s, %s, %s)
        """,
        (tenants["b"], tenants["ua"], new_hash()),
        "23503",
    )


def test_duplicate_recovery_code_rejected(db, tenants):
    digest = new_hash()

    db.execute(
        """
        INSERT INTO user_recovery_codes
            (company_id, user_id, code_hash)
        VALUES (%s, %s, %s)
        """,
        (tenants["a"], tenants["ua"], digest),
    )

    require_failure(
        db,
        """
        INSERT INTO user_recovery_codes
            (company_id, user_id, code_hash)
        VALUES (%s, %s, %s)
        """,
        (tenants["a"], tenants["ua"], digest),
        "23505",
    )
