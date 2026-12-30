
"""Tenant-scoped durable processing queue."""

from dataclasses import dataclass
import os
from uuid import UUID, uuid4

from sqlalchemy import text

from app.core.config import get_settings
from app.db.session import get_session_factory


RETRY_DELAYS = (
    30,
    120,
    600,
)

DEFAULT_MAX_ATTEMPTS = 4


def tenant(session, company):

    session.execute(
        text("""
            SELECT set_config(
                'app.company_id',
                :company,
                true
            )
        """),
        {
            "company": str(company),
        },
    )


def _configured_retry_delays() -> tuple[int, ...]:

    raw = os.getenv("DOCFLOW_WORKER_RETRY_DELAYS", "").strip()

    if not raw or get_settings().is_production:
        return RETRY_DELAYS

    try:
        parsed = tuple(
            int(part.strip())
            for part in raw.split(",")
            if part.strip()
        )
    except ValueError:
        return RETRY_DELAYS

    if not parsed or any(value < 1 for value in parsed):
        return RETRY_DELAYS

    return parsed


def retry_delay(attempt: int) -> int:

    if attempt < 1:

        raise ValueError(
            "Attempt must be positive"
        )

    delays = _configured_retry_delays()

    index = min(
        attempt - 1,
        len(delays) - 1,
    )

    return delays[index]


@dataclass(frozen=True)
class JobLease:

    id: UUID
    company: UUID
    document: UUID
    token: str
    attempts: int
    max_attempts: int


def enqueue(
    session,
    company,
    document,
    kind,
):

    if kind not in {
        "EXTRACT",
        "REPROCESS",
    }:

        raise ValueError(
            "Unsupported job kind"
        )

    tenant(session, company)

    params = {
        "company": company,
        "document": document,
        "kind": kind,
        "max_attempts": DEFAULT_MAX_ATTEMPTS,
    }

    session.execute(
        text("""
            SELECT id

            FROM documents

            WHERE company_id=:company
              AND id=:document

            FOR UPDATE
        """),
        params,
    ).scalar_one()

    existing = session.execute(
        text("""
            SELECT id

            FROM processing_jobs

            WHERE company_id=:company
              AND document_id=:document

              AND status IN (
                  'QUEUED',
                  'RUNNING'
              )

            ORDER BY created_at,id

            LIMIT 1
        """),
        params,
    ).scalar_one_or_none()

    if existing is not None:

        return existing

    return session.execute(
        text("""
            INSERT INTO processing_jobs(
                company_id,
                document_id,
                kind,
                max_attempts
            )

            VALUES (
                :company,
                :document,
                :kind,
                :max_attempts
            )

            RETURNING id
        """),
        params,
    ).scalar_one()


class ProcessingJobs:

    def __init__(
        self,
        factory=None,
    ):

        self.factory = (
            factory

            if factory is not None

            else get_session_factory()
        )

    def claim(
        self,
        company,
        worker,
    ):

        if not worker.strip():

            raise ValueError(
                "Worker ID is required"
            )

        token = f"{worker}:{uuid4()}"

        with self.factory.begin() as session:

            tenant(session, company)

            row = session.execute(
                text("""
                    SELECT
                        job_id,
                        company_id,
                        document_id

                    FROM jobs_claim_next(:token)
                """),
                {
                    "token": token,
                },
            ).mappings().one_or_none()

            if row is None:

                return None

            counts = session.execute(
                text("""
                    SELECT
                        attempts,
                        max_attempts

                    FROM processing_jobs

                    WHERE company_id=:company
                      AND id=:job
                """),
                {
                    "company": company,
                    "job": row["job_id"],
                },
            ).mappings().one()

            return JobLease(
                row["job_id"],
                row["company_id"],
                row["document_id"],
                token,
                counts["attempts"],
                counts["max_attempts"],
            )

    @staticmethod
    def params(lease):

        return {
            "company": lease.company,
            "job": lease.id,
            "document": lease.document,
            "token": lease.token,
        }

    def heartbeat(self, lease):

        with self.factory.begin() as session:

            tenant(session, lease.company)

            return session.execute(
                text("""
                    UPDATE processing_jobs

                    SET locked_at=clock_timestamp()

                    WHERE company_id=:company
                      AND id=:job
                      AND document_id=:document
                      AND status='RUNNING'
                      AND locked_by=:token

                    RETURNING id
                """),
                self.params(lease),
            ).scalar_one_or_none() is not None

    def settle(
        self,
        lease,
        *,
        success,
        apply_result=None,
    ):

        with self.factory.begin() as session:

            tenant(session, lease.company)

            params = self.params(lease)

            session.execute(
                text("""
                    SELECT id

                    FROM companies

                    WHERE id=:company

                    FOR UPDATE
                """),
                params,
            ).scalar_one()

            session.execute(
                text("""
                    SELECT id

                    FROM documents

                    WHERE company_id=:company
                      AND id=:document

                    FOR UPDATE
                """),
                params,
            ).scalar_one()

            row = session.execute(
                text("""
                    SELECT
                        attempts,
                        max_attempts

                    FROM processing_jobs

                    WHERE company_id=:company
                      AND id=:job
                      AND document_id=:document
                      AND status='RUNNING'
                      AND locked_by=:token

                    FOR UPDATE
                """),
                params,
            ).mappings().one_or_none()

            if row is None:

                return None

            dead = (
                not success

                and row["attempts"]
                >= row["max_attempts"]
            )

            status = (

                "SUCCEEDED"

                if success

                else "DEAD"

                if dead

                else "QUEUED"
            )

            if success or dead:

                if apply_result is None:

                    raise ValueError(
                        "Terminal job requires finalization"
                    )

                apply_result(
                    session,
                    lease,
                    dead,
                )

            params.update(
                status=status,

                delay=retry_delay(
                    row["attempts"]
                ),

                error=(
                    None
                    if success
                    else "PROCESSING_FAILED"
                ),
            )

            session.execute(
                text("""
                    UPDATE processing_jobs

                    SET status=:status,

                        locked_by=NULL,

                        locked_at=NULL,

                        last_error=:error,

                        run_after=CASE

                            WHEN :status='QUEUED'

                            THEN clock_timestamp()
                                + (:delay * interval '1 second')

                            ELSE run_after

                        END,

                        finished_at=CASE

                            WHEN :status='QUEUED'

                            THEN NULL

                            ELSE clock_timestamp()

                        END

                    WHERE company_id=:company
                      AND id=:job
                      AND locked_by=:token
                """),
                params,
            )

            return status

    def recover(
        self,
        company,
        older_than_seconds,
        apply_failure,
    ):

        if older_than_seconds <= 0:

            raise ValueError(
                "Lease timeout must be positive"
            )

        with self.factory.begin() as session:

            tenant(session, company)

            params = {
                "company": company,
                "age": older_than_seconds,
            }

            session.execute(
                text("""
                    SELECT id

                    FROM companies

                    WHERE id=:company

                    FOR UPDATE
                """),
                params,
            ).scalar_one()

            rows = session.execute(
                text("""
                    SELECT
                        id,
                        document_id,
                        attempts,
                        max_attempts,
                        locked_by

                    FROM processing_jobs

                    WHERE company_id=:company
                      AND status='RUNNING'

                      AND locked_at<(
                          clock_timestamp()
                          - (:age * interval '1 second')
                      )

                    ORDER BY id
                """),
                params,
            ).mappings().all()

            changed = 0

            for row in rows:

                lease = JobLease(
                    row["id"],
                    company,
                    row["document_id"],
                    row["locked_by"],
                    row["attempts"],
                    row["max_attempts"],
                )

                args = {
                    **self.params(lease),
                    "age": older_than_seconds,
                }

                session.execute(
                    text("""
                        SELECT id

                        FROM documents

                        WHERE company_id=:company
                          AND id=:document

                        FOR UPDATE
                    """),
                    args,
                ).scalar_one()

                owned = session.execute(
                    text("""
                        SELECT id

                        FROM processing_jobs

                        WHERE company_id=:company
                          AND id=:job
                          AND status='RUNNING'
                          AND locked_by=:token

                          AND locked_at<(
                              clock_timestamp()
                              - (:age * interval '1 second')
                          )

                        FOR UPDATE
                    """),
                    args,
                ).scalar_one_or_none()

                if owned is None:

                    continue

                dead = (
                    lease.attempts
                    >= lease.max_attempts
                )

                if dead:

                    apply_failure(
                        session,
                        lease,
                        True,
                    )

                args.update(
                    status=(
                        "DEAD"
                        if dead
                        else "QUEUED"
                    ),

                    delay=retry_delay(
                        lease.attempts
                    ),
                )

                session.execute(
                    text("""
                        UPDATE processing_jobs

                        SET status=:status,

                            locked_by=NULL,

                            locked_at=NULL,

                            last_error='LEASE_EXPIRED',

                            run_after=clock_timestamp()
                                + (:delay * interval '1 second'),

                            finished_at=CASE

                                WHEN :status='DEAD'

                                THEN clock_timestamp()

                                ELSE NULL

                            END

                        WHERE company_id=:company
                          AND id=:job
                          AND locked_by=:token
                    """),
                    args,
                )

                changed += 1

            return changed

    def metrics(self, company):

        with self.factory.begin() as session:

            tenant(session, company)

            rows = session.execute(
                text("""
                    SELECT
                        status,
                        count(*) AS total

                    FROM processing_jobs

                    WHERE company_id=:company

                    GROUP BY status
                """),
                {
                    "company": company,
                },
            ).mappings().all()

            counts = dict.fromkeys(
                (
                    "QUEUED",
                    "RUNNING",
                    "SUCCEEDED",
                    "FAILED",
                    "DEAD",
                ),
                0,
            )

            counts.update({
                row["status"]: row["total"]

                for row in rows
            })

            return counts
