
"""Bounded, replay-safe email synchronization."""

from time import sleep

from app.repositories.release_email_ingestion import (
    ReleaseEmailIngestionRepository,
)

from app.schemas.email_contracts import (
    EmailProviderError,
)


def fetch_with_retry(
    provider,
    *,
    since,
    cursor,
    limit,
    sleeper=sleep,
):

    for attempt in range(3):

        try:

            return provider.fetch_page(
                since=since,
                cursor=cursor,
                limit=limit,
            )

        except EmailProviderError as exc:

            if (
                not exc.retryable
                or attempt == 2
            ):
                raise

            sleeper(2 ** attempt)


def close_provider(provider):

    close = getattr(
        provider,
        "close",
        None,
    )

    if callable(close):

        close()


class EmailSyncService:

    def __init__(self, repository=None):

        self.repository = (
            repository
            or ReleaseEmailIngestionRepository()
        )

    def mark_health(
        self,
        company,
        connection,
        *,
        readiness=None,
        error=None,
    ):

        update = getattr(
            self.repository,
            "mark_health",
            None,
        )

        if callable(update):

            update(
                company,
                connection,
                readiness=readiness,
                error=error,
            )

    def sync(
        self,
        company,
        connection,
        provider,
        *,
        classify=None,
        days=30,
        page_size=20,
        max_pages=5,
    ):

        lease = None

        try:

            if (
                not 1 <= days <= 90
                or not 1 <= page_size <= 50
                or not 1 <= max_pages <= 20
            ):

                raise ValueError(
                    "Invalid synchronization bounds"
                )

            def unknown(message, attachment):
                return None

            classify = classify or unknown

            lease = self.repository.acquire(
                company,
                connection,
                days=days,
            )

            cursor = lease["cursor_value"]

            counts = {
                "messages": 0,
                "documents": 0,
                "duplicates": 0,
                "review": 0,
                "rejected": 0,
            }

            reset_used = False

            for _ in range(max_pages):

                try:

                    page = fetch_with_retry(
                        provider,
                        since=lease["history_start_at"],
                        cursor=cursor,
                        limit=page_size,
                    )

                except EmailProviderError as exc:

                    if (
                        not cursor
                        or reset_used
                        or exc.category not in {
                            "CURSOR_EXPIRED",
                            "CURSOR_RESET_REQUIRED",
                        }
                    ):
                        raise

                    self.repository.reset_cursor(
                        lease
                    )

                    reset_used = True
                    cursor = None

                    page = fetch_with_retry(
                        provider,
                        since=lease["history_start_at"],
                        cursor=None,
                        limit=page_size,
                    )

                if page.has_more and (
                    not page.next_cursor
                    or page.next_cursor == cursor
                ):

                    raise EmailProviderError(
                        "INVALID_CURSOR"
                    )

                result = self.repository.save_page(
                    lease,
                    page,
                    classify,
                )

                for key in counts:

                    counts[key] += result[key]

                cursor = page.next_cursor

                if not page.has_more:

                    self.mark_health(
                        company,
                        connection,
                        readiness=getattr(
                            provider,
                            "verification_mode",
                            None,
                        ),
                    )

                    return {
                        **counts,
                        "has_more": False,
                    }

            return {
                **counts,
                "has_more": True,
            }

        except EmailProviderError as exc:

            if exc.category not in {
                "SYNC_BUSY",
                "CONNECTION_PAUSED",
                "SYNC_LEASE_LOST",
            }:

                self.mark_health(
                    company,
                    connection,
                    error=exc.category[:100],
                )

            raise

        finally:

            try:

                if lease is not None:

                    self.repository.release(
                        lease
                    )

            finally:

                close_provider(provider)

    def import_reviewed(
        self,
        company,
        connection,
        message_id,
        attachment_id,
        actor,
        provider,
        kind,
    ):

        try:

            target = self.repository.review_target(
                company,
                connection,
                message_id,
                attachment_id,
            )

            if target["processing_result"] not in {
                "PENDING_REVIEW",
                "LINKED",
            }:

                raise EmailProviderError(
                    "ATTACHMENT_NOT_REVIEWABLE"
                )

            since = target["received_at"]

            if since is None:

                raise EmailProviderError(
                    "ATTACHMENT_UNAVAILABLE"
                )

            cursor = None

            for _ in range(20):

                page = fetch_with_retry(
                    provider,
                    since=since,
                    cursor=cursor,
                    limit=50,
                )

                for message in page.messages:

                    if (
                        message.provider_id
                        != target["provider_message_id"]
                    ):

                        continue

                    for attachment in message.attachments:

                        if (
                            attachment.provider_id
                            != target["provider_attachment_id"]
                        ):

                            continue

                        return self.repository.import_reviewed(
                            company,
                            connection,
                            message_id,
                            attachment_id,
                            actor,
                            target,
                            message,
                            attachment,
                            kind,
                        )

                if not page.has_more:

                    break

                if (
                    not page.next_cursor
                    or page.next_cursor == cursor
                ):

                    raise EmailProviderError(
                        "INVALID_CURSOR"
                    )

                cursor = page.next_cursor

            raise EmailProviderError(
                "ATTACHMENT_REFETCH_REQUIRED"
            )

        finally:

            close_provider(provider)
