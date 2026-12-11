"""Periodic tenant-scoped email sync with an injected authorized provider factory."""
import argparse
import logging
from importlib import import_module
from threading import Event
from uuid import UUID

from app.integrations.email_classifier import MailClassifierAdapter, configured_classifier
from app.repositories.email_connections_repository import EmailConnectionsRepository
from app.schemas.email_contracts import EmailProviderError
from app.services.email_sync_service import EmailSyncService

logger = logging.getLogger(__name__)


class EmailSyncWorker:
    def __init__(self, provider_factory, *, repository=None, service=None, classify=None):
        self.provider_factory = provider_factory
        self.repository = repository or EmailConnectionsRepository()
        self.service = service or EmailSyncService()
        self.classify = classify or configured_classifier()

    def run_once(self, company):
        results = {'synced': 0, 'skipped': 0, 'failed': 0}
        for row in self.repository.list(company):
            if row.get('disconnected_at') is not None:
                results['skipped'] += 1
                continue
            try:
                connection = self.repository.get(company, row['id'])
                provider = self.provider_factory(connection)
                self.service.sync(company, row['id'], provider, classify=self.classify)
                results['synced'] += 1
            except EmailProviderError as exc:
                if exc.category in ('SYNC_BUSY', 'EXTERNAL_ACCESS_PENDING', 'CONNECTION_UNAVAILABLE'):
                    results['skipped'] += 1
                else:
                    results['failed'] += 1
                    logger.warning('Email sync failed: %s', type(exc).__name__)
            except Exception as exc:
                results['failed'] += 1
                logger.warning('Email sync failed: %s', type(exc).__name__)
        return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--company', action='append', type=UUID, required=True)
    parser.add_argument('--provider-factory', required=True, help='Trusted module:callable from deployment')
    parser.add_argument('--interval-seconds', type=int, default=300)
    parser.add_argument('--enable-ai-classification', action='store_true')
    args = parser.parse_args()
    if args.interval_seconds < 30:
        parser.error('Minimum interval is 30 seconds')
    module, separator, name = args.provider_factory.partition(':')
    if not separator or not module or not name:
        parser.error('Use module:callable')
    factory = getattr(import_module(module), name)
    if not callable(factory):
        parser.error('Provider factory must be callable')
    worker = EmailSyncWorker(factory, classify=MailClassifierAdapter() if args.enable_ai_classification else None)
    stop = Event()
    logging.basicConfig(level=logging.INFO)
    try:
        while True:
            for company in args.company:
                try:
                    worker.run_once(company)
                except Exception as exc:
                    logger.warning('Email worker cycle failed: %s', type(exc).__name__)
            stop.wait(args.interval_seconds)
    except KeyboardInterrupt:
        return


if __name__ == '__main__':
    main()
