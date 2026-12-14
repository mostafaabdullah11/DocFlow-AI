"""Migration 142: use only the existing isolated *_test fixture."""

from uuid import uuid4

from conftest import require_failure


def test_legal_history_and_tenant_scope(
    db,
    tenants,
):

    a = tenants["a"]
    b = tenants["b"]

    ua = tenants["ua"]
    ub = tenants["ub"]

    version = str(uuid4())

    db.execute(
        """
        INSERT INTO legal_documents(
            kind,
            version,
            content
        )
        VALUES (
            'terms',
            %s,
            'test policy'
        )
        """,
        (version,),
    )

    for company, user in [
        (a, ua),
        (b, ub),
    ]:

        db.execute(
            """
            INSERT INTO user_consents(
                company_id,
                user_id,
                kind,
                version
            )
            VALUES (
                %s,
                %s,
                'terms',
                %s
            )
            """,
            (
                company,
                user,
                version,
            ),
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
        (a,),
    )

    assert db.execute(
        """
        SELECT user_id::text
        FROM user_consents
        WHERE version=%s
        """,
        (version,),
    ).fetchall() == [(ua,)]

    require_failure(
        db,
        """
        DELETE FROM user_consents
        WHERE version=%s
        """,
        (version,),
        "42501",
    )

    require_failure(
        db,
        """
        UPDATE legal_documents

        SET content='changed'

        WHERE version=%s
        """,
        (version,),
        "42501",
    )


def test_only_one_current_policy_per_kind(db):

    db.execute(
        """
        UPDATE legal_documents

        SET is_current=false

        WHERE kind='privacy'
        """
    )

    db.execute(
        """
        INSERT INTO legal_documents(
            kind,
            version,
            content,
            is_current
        )
        VALUES (
            'privacy',
            %s,
            'test policy',
            true
        )
        """,
        (str(uuid4()),),
    )

    require_failure(
        db,
        """
        INSERT INTO legal_documents(
            kind,
            version,
            content,
            is_current
        )
        VALUES (
            'privacy',
            %s,
            'another policy',
            true
        )
        """,
        (str(uuid4()),),
        "23505",
    )


def test_pending_company_cannot_have_activation_timestamp(
    db,
    tenants,
):

    require_failure(
        db,
        """
        UPDATE companies

        SET
            registration_pending=true,

            registration_activated_at=now()

        WHERE id=%s
        """,
        (tenants["a"],),
        "23514",
    )