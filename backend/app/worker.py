
"""Durable document processing worker."""

import argparse
import logging
import multiprocessing
import os
import signal

from concurrent.futures import ThreadPoolExecutor

from pathlib import Path
from threading import Event
from uuid import UUID
from app.core.release_support import (
    list_worker_companies,
    worker_companies_for_cycle,
)

from app.core.config import get_settings

from app.core.observability import configure_logging

from app.repositories.release_workflow_repository import (
    ReleaseWorkflow,
)

from app.services.processing_service import (
    verify_processing_configuration,
)

from app.services.processing_worker import (
    ProcessingWorker,
)


logger = logging.getLogger(
    "docflow.release_worker"
)


def extraction_process(connection, row):

    try:

        settings = get_settings()

        configure_logging(
            settings.LOG_LEVEL
        )

        verify_processing_configuration()

        content = bytes(row["file_data"])

        filename = row["original_filename"]

        kind = row["doc_type"]

        if settings.AI_PROCESSING_MODE == "fake":

            from app.services.processing_service import (
                fake_output,
            )

            result = fake_output(
                content,
                filename,
                kind,
            )

        elif Path(filename).suffix.lower() == ".xlsx":

            from app.integrations.extended_sources import (
                extract_spreadsheet,
            )

            result = extract_spreadsheet(
                content,
                kind,
            )

        else:

            from app.integrations.real_ai_adapter import (
                RealAIAdapter,
            )

            result = RealAIAdapter().extract_for_storage(
                content,
                filename,
                kind,
            )

        connection.send(
            ("success", result)
        )

    except Exception as exc:

        connection.send(
            (
                "failure",
                type(exc).__name__,
            )
        )

    finally:
        connection.close()


class ReleaseProcessingWorker(ProcessingWorker):

    def __init__(
        self,
        *,
        timeout_seconds=120,
        lease_seconds=600,
    ):

        super().__init__(
            lease_seconds=lease_seconds,
        )

        if timeout_seconds <= 0:

            raise ValueError(
                "Timeout must be positive."
            )

        self.timeout_seconds = timeout_seconds

        self.workflow = ReleaseWorkflow(
            self.jobs.factory
        )

    def extract(self, row):

        context = multiprocessing.get_context(
            "spawn"
        )

        receiver, sender = context.Pipe(
            duplex=False
        )

        process = context.Process(
            target=extraction_process,
            args=(
                sender,
                row,
            ),
        )

        try:

            process.start()

        except Exception:

            sender.close()

            receiver.close()

            raise

        sender.close()

        try:

            if not receiver.poll(
                self.timeout_seconds
            ):

                raise TimeoutError(
                    "Extraction timed out."
                )

            try:

                outcome, result = receiver.recv()

            except EOFError as exc:

                raise RuntimeError(
                    "Extraction process stopped unexpectedly."
                ) from exc

            if outcome != "success":

                raise RuntimeError(
                    "Document extraction failed."
                )

            return result

        finally:

            receiver.close()

            process.join(timeout=1)

            if process.is_alive():

                process.terminate()

                process.join(timeout=5)

            if process.is_alive():

                process.kill()

                process.join()

            process.close()


def worker_loop(
    worker,
    companies,
    stop,
    poll_seconds,
):

    while not stop.is_set():

        worked = False

        for company in worker_companies_for_cycle(companies):

            if stop.is_set():
                break

            try:

                worked = (
                    worker.run_once(company)
                    or worked
                )

            except Exception as exc:

                logger.warning(
                    "Worker iteration failed: %s",
                    type(exc).__name__,
                )

        if not worked:

            stop.wait(poll_seconds)


def environment_integer(name, default):

    try:

        return int(
            os.getenv(
                name,
                str(default),
            )
        )

    except ValueError as exc:

        raise RuntimeError(
            f"{name} must be an integer."
        ) from exc


def main():

    parser = argparse.ArgumentParser(
        description=__doc__,
    )

    parser.add_argument(
        "--company",
        action="append",
        type=UUID,
        required=False,
    )

    parser.add_argument(
        "--poll-seconds",
        type=float,
        default=2,
    )

    parser.add_argument(
        "--concurrency",
        type=int,
        default=environment_integer(
            "WORKER_CONCURRENCY",
            2,
        ),
    )

    parser.add_argument(
        "--timeout-seconds",
        type=int,
        default=environment_integer(
            "WORKER_TIMEOUT_SECONDS",
            120,
        ),
    )

    parser.add_argument(
        "--lease-seconds",
        type=int,
        default=600,
    )

    args = parser.parse_args()

    if not 1 <= args.concurrency <= 8:

        parser.error(
            "Concurrency must be between 1 and 8."
        )

    if args.timeout_seconds <= 0:

        parser.error(
            "Timeout must be positive."
        )

    if args.poll_seconds <= 0:

        parser.error(
            "Polling interval must be positive."
        )

    if args.lease_seconds < 3:

        parser.error(
            "Invalid lease duration."
        )

    settings = get_settings()

    if settings.AUTH_STORAGE != "postgres":

        parser.error(
            "Durable processing requires PostgreSQL."
        )

    configure_logging(settings.LOG_LEVEL)

    verify_processing_configuration()

    companies = list(
        dict.fromkeys(args.company or [])
    )

    try:
        list_worker_companies(companies)

    except Exception:

        parser.error(
            "Automatic discovery requires the approved "
            "database worker interface. "
            "Use an explicit --company until configured."
        )

    stop = Event()

    def shutdown(signum, frame):
        stop.set()

    signal.signal(
        signal.SIGINT,
        shutdown,
    )

    if hasattr(signal, "SIGTERM"):

        signal.signal(
            signal.SIGTERM,
            shutdown,
        )

    workers = [
        ReleaseProcessingWorker(
            timeout_seconds=args.timeout_seconds,
            lease_seconds=args.lease_seconds,
        )
        for _ in range(args.concurrency)
    ]

    logger.info(
        "Document processing worker started."
    )

    with ThreadPoolExecutor(
        max_workers=args.concurrency,
    ) as executor:

        futures = [
            executor.submit(
                worker_loop,
                worker,
                companies,
                stop,
                args.poll_seconds,
            )
            for worker in workers
        ]

        try:

            while not stop.wait(1):

                for future in futures:

                    if future.done():

                        if future.exception() is not None:

                            logger.error(
                                "Document worker stopped unexpectedly."
                            )

                        stop.set()

                        break

        finally:
            stop.set()

    logger.info(
        "Document processing worker stopped."
    )


if __name__ == "__main__":

    multiprocessing.freeze_support()

    main()
