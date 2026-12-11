
import hashlib
from uuid import uuid4

from conftest import require_failure


def token_hash():
    return hashlib.sha256(uuid4().bytes).hexdigest()


def create_session(db, company_id, user_id, digest=None, family_id=None):
    digest = digest or token_hash()
    family_id = family_id or uuid4()

    return db.execute(
        """
        INSERT INTO user_sessions (
            company_id,
            user_id,
            refresh_token_hash,
            family_id,
            idle_expires_at,
            absolute_expires_at
        )
        VALUES (
            %s, %s, %s, %s,
            now() + interval '30 minutes',
            now() + interval '7 days'
        )
        RETURNING id, family_id, refresh_token_hash
        """,
        (company_id, user_id, digest, family_id),
    ).fetchone()


def test_session_created_with_defaults(db, tenants):
    session_id, family_id, digest = create_session(
        db, tenants["a"], tenants["ua"]
    )

    row = db.execute(
        """
        SELECT company_id, user_id, revoked_at,
               previous_token_hash, last_used_at
        FROM user_sessions
        WHERE id = %s
        """,
        (session_id,),
    ).fetchone()

    assert str(row[0]) == tenants["a"]
    assert str(row[1]) == tenants["ua"]
    assert row[2] is None
    assert row[3] is None
    assert row[4] is not None
    assert family_id is not None
    assert len(digest) == 64


def test_refresh_token_hash_must_be_unique(db, tenants):
    digest = token_hash()

    create_session(
        db, tenants["a"], tenants["ua"], digest=digest
    )

    require_failure(
        db,
        """
        INSERT INTO user_sessions (
            company_id, user_id, refresh_token_hash,
            idle_expires_at, absolute_expires_at
        )
        VALUES (
            %s, %s, %s,
            now() + interval '30 minutes',
            now() + interval '7 days'
        )
        """,
        (tenants["b"], tenants["ub"], digest),
        "23505",
    )


def test_cross_tenant_session_rejected(db, tenants):
    require_failure(
        db,
        """
        INSERT INTO user_sessions (
            company_id, user_id, refresh_token_hash,
            idle_expires_at, absolute_expires_at
        )
        VALUES (
            %s, %s, %s,
            now() + interval '30 minutes',
            now() + interval '7 days'
        )
        """,
        (tenants["b"], tenants["ua"], token_hash()),
        "23503",
    )


def test_invalid_expiration_rejected(db, tenants):
    require_failure(
        db,
        """
        INSERT INTO user_sessions (
            company_id, user_id, refresh_token_hash,
            idle_expires_at, absolute_expires_at
        )
        VALUES (
            %s, %s, %s,
            now() + interval '10 days',
            now() + interval '7 days'
        )
        """,
        (tenants["a"], tenants["ua"], token_hash()),
        "23514",
    )


def test_previous_hash_cannot_equal_current(db, tenants):
    digest = token_hash()

    require_failure(
        db,
        """
        INSERT INTO user_sessions (
            company_id, user_id,
            refresh_token_hash, previous_token_hash,
            idle_expires_at, absolute_expires_at
        )
        VALUES (
            %s, %s, %s, %s,
            now() + interval '30 minutes',
            now() + interval '7 days'
        )
        """,
        (tenants["a"], tenants["ua"], digest, digest),
        "23514",
    )


def test_atomic_refresh_token_rotation(db, tenants):
    old_hash = token_hash()
    new_hash = token_hash()

    session_id, family_id, _ = create_session(
        db, tenants["a"], tenants["ua"], digest=old_hash
    )

    result = db.execute(
        """
        UPDATE user_sessions
        SET previous_token_hash = refresh_token_hash,
            refresh_token_hash = %s,
            last_used_at = now()
        WHERE id = %s
          AND refresh_token_hash = %s
          AND revoked_at IS NULL
          AND idle_expires_at > now()
          AND absolute_expires_at > now()
        RETURNING previous_token_hash,
                  refresh_token_hash,
                  family_id
        """,
        (new_hash, session_id, old_hash),
    ).fetchone()

    assert result is not None
    assert result[0] == old_hash
    assert result[1] == new_hash
    assert result[2] == family_id

    # Retrying with the old token must not rotate the row again.
    retry = db.execute(
        """
        UPDATE user_sessions
        SET refresh_token_hash = %s
        WHERE id = %s
          AND refresh_token_hash = %s
        RETURNING id
        """,
        (token_hash(), session_id, old_hash),
    ).fetchone()

    assert retry is None


def test_revoke_entire_session_family(db, tenants):
    family_id = uuid4()

    create_session(
        db, tenants["a"], tenants["ua"], family_id=family_id
    )

    create_session(
        db, tenants["a"], tenants["ua"], family_id=family_id
    )

    revoked = db.execute(
        """
        UPDATE user_sessions
        SET revoked_at = now(),
            revoked_reason = 'TOKEN_REUSE'
        WHERE company_id = %s
          AND family_id = %s
          AND revoked_at IS NULL
        RETURNING id
        """,
        (tenants["a"], family_id),
    ).fetchall()

    assert len(revoked) == 2


def test_revocation_reason_requires_timestamp(db, tenants):
    session_id, _, _ = create_session(
        db, tenants["a"], tenants["ua"]
    )

    require_failure(
        db,
        """
        UPDATE user_sessions
        SET revoked_reason = 'LOGOUT'
        WHERE id = %s
        """,
        (session_id,),
        "23514",
    )
