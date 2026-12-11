
"""Periodic synchronization for authorized tenant mailboxes."""

import argparse
import logging
import signal

from importlib import import_module
from threading import Event
from uuid import UUID
from app.core.release_support import (
    list_worker_companies,
    worker_companies_for_cycle,
)

from app.integrations.connector_runtime import is_paused

from app.integrations.email_classifier import (
    MailClassifierAdapter,
    configured_classifier,
)

from app.integrations.imap_runtime import (
    configured_mail_provider,
)

from app.repositories.email_connections_repository import (
    EmailConnectionsRepository,
)

from app.schemas.email_contracts import EmailProviderError

from app.services.email_sync_service import EmailSyncService


logger = logging.getLogger(
    "docflow.email_worker"
)


SKIPPED_ERRORS = {
    "SYNC_BUSY",
    "EXTERNAL_ACCESS_PENDING",
    "CONNECTION_UNAVAILABLE",
    "CONNECTION_PAUSED",
    "SYNC_LEASE_LOST",
}


class EmailSyncWorker:

    def __init__(
        self,
        provider_factory=None,
        *,
        repository=None,
        service=None,
        classify=None,
    ):

        self.provider_factory = (
            provider_factory
            or configured_mail_provider
        )

        self.repository = (
            repository
            or EmailConnectionsRepository()
        )

        self.service = (
            service
            or EmailSyncService()
        )

        self.classify = (
            classify
            or configured_classifier()
        )

    def run_once(self, company, stop=None):

        results = {
            "synced": 0,
            "skipped": 0,
            "failed": 0,
        }

        for row in self.repository.list(company):

            if stop is not None and stop.is_set():
                break

            if row.get("disconnected_at") is not None:

                results["skipped"] += 1

                continue

            try:

                if (
                    isinstance(
                        self.repository,
                        EmailConnectionsRepository,
                    )
                    and is_paused(
                        company,
                        row["id"],
                    )
                ):

                    results["skipped"] += 1

                    continue

                connection = self.repository.get(
                    company,
                    row["id"],
                )

                provider = self.provider_factory(
                    connection
                )

                self.service.sync(
                    company,
                    row["id"],
                    provider,
                    classify=self.classify,
                    days=30,
                )

                results["synced"] += 1

            except EmailProviderError as exc:

                if exc.category in SKIPPED_ERRORS:

                    results["skipped"] += 1

                else:

                    results["failed"] += 1

                    logger.warning(
                        "Email provider failure: %s",
                        exc.category,
                    )

            except Exception as exc:

                results["failed"] += 1

                logger.warning(
                    "Email worker failure: %s",
                    type(exc).__name__,
                )

        return results


def load_factory(value):

    if not value:
        return configured_mail_provider

    module, separator, name = value.partition(":")

    if not separator or not module or not name:
        raise ValueError(
            "Provider factory must use module:callable."
        )

    factory = getattr(
        import_module(module),
        name,
    )

    if not callable(factory):
        raise ValueError("Invalid provider factory.")

    return factory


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
        "--provider-factory",
        default=None,
    )

    parser.add_argument(
        "--interval-seconds",
        type=int,
        default=300,
    )

    parser.add_argument(
        "--enable-ai-classification",
        action="store_true",
    )

    args = parser.parse_args()

    if args.interval_seconds < 30:
        parser.error(
            "Minimum synchronization interval is 30 seconds."
        )

    try:
        factory = load_factory(
            args.provider_factory
        )

    except (
        ValueError,
        ImportError,
        AttributeError,
    ):
        parser.error("Invalid provider factory.")

    worker = EmailSyncWorker(
        factory,
        classify=(
            MailClassifierAdapter()
            if args.enable_ai_classification
            else configured_classifier()
        ),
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

    logging.basicConfig(
        level=logging.INFO,
    )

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

    logger.info(
        "Email synchronization worker started."
    )

    while not stop.is_set():

        for company in worker_companies_for_cycle(companies):

            if stop.is_set():
                break

            try:

                worker.run_once(
                    company,
                    stop=stop,
                )

            except Exception as exc:

                logger.warning(
                    "Synchronization cycle failed: %s",
                    type(exc).__name__,
                )

        stop.wait(args.interval_seconds)

    logger.info(
        "Email synchronization worker stopped."
    )


if __name__ == "__main__":
    main()
