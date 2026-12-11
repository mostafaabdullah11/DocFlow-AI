"""Separate durable processing worker."""

import argparse
import logging
import socket

from threading import Event, Thread
from time import perf_counter
from uuid import UUID, uuid4

from sqlalchemy import text

from app.core.config import get_settings

from app.core.observability import (
    configure_logging,
    record_worker,
)

from app.integrations.real_ai_adapter import (
    RealAIAdapter,
)

from app.repositories.postgres_workflow_repository import (
    PostgresWorkflow,
)

from app.repositories.processing_jobs_repository import (
    ProcessingJobs,
    tenant,
)

from app.services.processing_service import (
    fake_output,
    verify_processing_configuration,
)


logger = logging.getLogger("docflow.worker")


class ProcessingWorker:

    def __init__(
        self,
        factory=None,
        *,
        worker_id=None,
        lease_seconds=120,
    ):

        if lease_seconds < 3:
            raise ValueError(
                "Lease timeout must be at least three seconds"
            )

        self.jobs = ProcessingJobs(factory)

        self.workflow = PostgresWorkflow(
            self.jobs.factory
        )

        self.worker_id = (
            worker_id
            or f"{socket.gethostname()}:{uuid4()}"
        )

        self.lease_seconds = lease_seconds

    def load_input(self, lease):

        with self.jobs.factory.begin() as session:

            tenant(session, lease.company)

            return dict(
                session.execute(text("""
                    SELECT
                        status,
                        updated_at,
                        original_filename,
                        doc_type,
                        file_data
                    FROM documents
                    WHERE company_id=:company
                        AND id=:document
                """), self.jobs.params(lease))
                .mappings()
                .one()
            )

    def extract(self, row):

        verify_processing_configuration()

        adapter = (
            fake_output
            if get_settings().AI_PROCESSING_MODE == "fake"
            else RealAIAdapter().extract_for_storage
        )

        return adapter(
            bytes(row["file_data"]),
            row["original_filename"],
            row["doc_type"],
        )

    def finalize_failure(
        self,
        session,
        lease,
        terminal_failure,
    ):

        if not terminal_failure:
            return

        session.execute(text("""
            WITH changed AS (
                UPDATE documents
                SET
                    status='PENDING_REVIEW',
                    extraction_outcome='FAILED',
                    error_message=
                        'Extraction failed. Manual entry is available.',
                    updated_at=clock_timestamp()
                WHERE company_id=:company
                    AND id=:document
                    AND status='PROCESSING'
                RETURNING company_id, id, uploaded_by
            )

            INSERT INTO notifications(
                company_id,
                user_id,
                event_code,
                title,
                body,
                entity_type,
                entity_id
            )

            SELECT
                d.company_id,
                d.uploaded_by,
                'N2',
                'Processing failed',
                'Manual entry is available.',
                'document',
                d.id

            FROM changed d

            WHERE NOT EXISTS (
                SELECT 1
                FROM user_notification_preferences p
                WHERE p.company_id=d.company_id
                    AND p.user_id=d.uploaded_by
                    AND p.event_code='N2'
                    AND NOT p.in_app_enabled
            )
        """), self.jobs.params(lease))

    def run_once(self, company):

        self.jobs.recover(
            company,
            self.lease_seconds,
            self.finalize_failure,
        )

        lease = self.jobs.claim(
            company,
            self.worker_id,
        )

        if lease is None:
            return False

        started = perf_counter()

        outcome = "lease_lost"

        stop = Event()
        lost = Event()

        def heartbeat_loop():

            while not stop.wait(
                self.lease_seconds / 3
            ):

                try:

                    if not self.jobs.heartbeat(lease):

                        lost.set()
                        return

                except Exception:

                    logger.warning(
                        "Worker heartbeat failed"
                    )

                    lost.set()
                    return

        thread = Thread(
            target=heartbeat_loop,
            daemon=True,
        )

        thread.start()

        try:

            row = self.load_input(lease)

            if row["status"] != "PROCESSING":
                raise RuntimeError(
                    "Document is not processing"
                )

            output = self.extract(row)

            if output.outcome == "FAILED":
                raise RuntimeError(
                    "Extraction failed"
                )

            def apply_result(
                session,
                current,
                terminal_failure,
            ):

                if terminal_failure:
                    raise RuntimeError(
                        "Unexpected terminal failure"
                    )

                saved = self.workflow.finish_processing(
                    current.company,
                    current.document,
                    row["updated_at"],
                    output,
                    transaction=session,
                )

                if not saved:
                    raise RuntimeError(
                        "Document revision changed"
                    )

                session.execute(text("""
                    INSERT INTO notifications(
                        company_id,
                        user_id,
                        event_code,
                        title,
                        body,
                        entity_type,
                        entity_id
                    )

                    SELECT
                        d.company_id,
                        d.uploaded_by,
                        'N1',
                        'Processing completed',
                        'Document is ready for review.',
                        'document',
                        d.id

                    FROM documents d

                    WHERE d.company_id=:company
                        AND d.id=:document

                        AND NOT EXISTS (
                            SELECT 1
                            FROM user_notification_preferences p
                            WHERE p.company_id=d.company_id
                                AND p.user_id=d.uploaded_by
                                AND p.event_code='N1'
                                AND NOT p.in_app_enabled
                        )
                """), self.jobs.params(current))

            if not lost.is_set():

                settled = self.jobs.settle(
                    lease,
                    success=True,
                    apply_result=apply_result,
                )

                outcome = (
                    "success"
                    if settled
                    else "lease_lost"
                )

        except Exception as exc:

            logger.warning(
                "Processing attempt failed: %s",
                type(exc).__name__,
            )

            if not lost.is_set():

                settled = self.jobs.settle(
                    lease,
                    success=False,
                    apply_result=self.finalize_failure,
                )

                outcome = {
                    "QUEUED": "retry",
                    "DEAD": "dead",
                }.get(settled, "lease_lost")

        finally:

            stop.set()
            thread.join()

            record_worker(
                outcome,
                perf_counter() - started,
            )

        return True


def main():

    parser = argparse.ArgumentParser(
        description=__doc__
    )

    parser.add_argument(
        "--company",
        action="append",
        type=UUID,
        required=True,
    )

    parser.add_argument(
        "--poll-seconds",
        type=float,
        default=2,
    )

    parser.add_argument(
        "--lease-seconds",
        type=int,
        default=120,
    )

    args = parser.parse_args()

    if args.poll_seconds <= 0:

        parser.error(
            "poll interval must be positive"
        )

    if get_settings().AUTH_STORAGE != "postgres":

        parser.error(
            "Worker requires PostgreSQL storage"
        )

    configure_logging(
        get_settings().LOG_LEVEL
    )

    verify_processing_configuration()

    worker = ProcessingWorker(
        lease_seconds=args.lease_seconds
    )

    stop = Event()

    try:

        while True:

            worked = False

            for company in args.company:

                try:

                    worked = (
                        worker.run_once(company)
                        or worked
                    )

                except Exception as exc:

                    logger.error(
                        "Worker iteration failed: %s",
                        type(exc).__name__,
                    )

            if not worked:
                stop.wait(args.poll_seconds)

    except KeyboardInterrupt:
        return


if __name__ == "__main__":
    main()