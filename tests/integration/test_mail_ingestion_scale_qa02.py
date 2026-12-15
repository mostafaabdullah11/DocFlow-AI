"""QA-02-M: 1,000 synthetic messages across 100 threads through the real ingestion path.

Uses the production ``EmailSyncService`` + ``ReleaseEmailIngestionRepository``
against the disposable ``*_test`` database. The mailbox is a deterministic,
in-memory fake (no private mailbox, no network). Covered:

* historical scan in bounded pages, resumed by *new* service/repository
  instances (simulated worker restarts) from the stored cursor;
* transient provider errors (429-style, retryable) retried with backoff;
* a non-retryable failure mid-scan releases the lease and loses nothing;
* forwards / re-sent attachments (same bytes) reuse one canonical document;
* body-only Arabic/English messages create no document;
* unsupported/oversize attachments are REJECTED, unknown kinds wait for review;
* a full historical replay leaves messages, threads, attachments, documents
  and source links unchanged (idempotent);
* another company cannot read the inbox; disconnect stops ingestion.
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID

import pytest

ROOT = Path(__file__).resolve().parents[2]
PDF = (ROOT / "ai-eval" / "documents" / "po_01.pdf").read_bytes()

THREADS, PER_THREAD = 100, 10            # 1,000 messages
NOW = datetime.now(timezone.utc)


@pytest.fixture(scope="module")
def mail(client):
    # ``client`` configured the application for the disposable database.
    backend = str(ROOT / "backend")
    if backend not in sys.path:
        sys.path.insert(0, backend)
    from app.integrations.email_providers import MockEmailProvider
    from app.repositories.release_email_ingestion import ReleaseEmailIngestionRepository
    from app.schemas.email_contracts import EmailAttachment, EmailMessage, EmailProviderError
    from app.services.email_sync_service import EmailSyncService
    return dict(Mock=MockEmailProvider, Repo=ReleaseEmailIngestionRepository, Att=EmailAttachment,
                Msg=EmailMessage, Err=EmailProviderError, Service=EmailSyncService)


def build_mailbox(mail):
    """Deterministic 100-thread mailbox with forwards, duplicates and body-only POs."""
    Att, Msg = mail["Att"], mail["Msg"]
    messages, expect = [], dict(attachments=0, unique_supported=set(), rejected=0, review=0)
    for t in range(THREADS):
        for m in range(PER_THREAD):
            n = t * PER_THREAD + m
            received = NOW - timedelta(days=20) + timedelta(minutes=n)
            attachments = ()
            subject = f"PO {t:03d} update {m}" if t % 2 else f"أمر شراء {t:03d} - تحديث {m}"
            if m == 0:                       # original PDF in every thread (unique bytes)
                body = PDF + f"\n%qa-thread-{t}\n".encode()
                kind = "PO" if t % 2 else "INVOICE"
                attachments = (Att(f"a{n}", f"{kind.lower()}-{t}.pdf", "application/pdf", body),)
                expect["unique_supported"].add((kind, body))
            elif m == 3:                     # forward of the thread's original (same bytes)
                body = PDF + f"\n%qa-thread-{t}\n".encode()
                kind = "PO" if t % 2 else "INVOICE"
                attachments = (Att(f"a{n}", f"Fwd {kind.lower()}-{t}.pdf", "application/pdf", body),)
            elif m == 5 and t % 10 == 0:     # unsupported executable attachment
                attachments = (Att(f"a{n}", "tool.exe", "application/x-msdownload", b"MZ\x90\x00"),)
                expect["rejected"] += 1
            elif m == 7 and t % 20 == 0:     # supported file the classifier cannot type
                attachments = (Att(f"a{n}", f"notes-{t}.pdf", "application/pdf",
                                   PDF + f"\n%qa-notes-{t}\n".encode()),)
                expect["review"] += 1
            expect["attachments"] += len(attachments)
            messages.append(Msg(provider_id=f"msg-{n:04d}", thread_id=f"thr-{t:03d}", received_at=received,
                                subject=subject, sender=f"supplier{t}@example.com",
                                recipients=("ap@example.com",), rfc_message_id=f"<{n}@example.com>",
                                attachments=attachments))
    return tuple(messages), expect


def classify(message, attachment):
    name = attachment.filename.lower()
    if "notes" in name:
        return None
    return "PO" if "po-" in name else "INVOICE"


class FlakyProvider:
    """Wraps the fake mailbox: retryable 429s, and optionally a hard failure on call N."""

    def __init__(self, inner, err, *, retryable_on=(), fail_on=None):
        self.inner, self.err, self.calls = inner, err, 0
        self.retryable_on, self.fail_on = set(retryable_on), fail_on
        self.closed = False

    def fetch_page(self, **kw):
        self.calls += 1
        if self.calls in self.retryable_on:
            raise self.err("RATE_LIMITED", retryable=True)
        if self.calls == self.fail_on:
            raise self.err("PROVIDER_UNAVAILABLE")
        return self.inner.fetch_page(**kw)

    def close(self):
        self.closed = True


def snapshot(db, company, connection):
    with db.cursor() as cur:
        def q(sql):
            cur.execute(sql, {"c": company, "k": connection})
            return sorted(tuple(str(x) for x in r) for r in cur.fetchall())
        return dict(
            threads=q("SELECT provider_thread_id, id FROM email_threads WHERE company_id=%(c)s AND connection_id=%(k)s"),
            messages=q("SELECT provider_message_id, id, thread_id FROM email_messages WHERE company_id=%(c)s AND connection_id=%(k)s"),
            attachments=q("""SELECT a.provider_attachment_id, a.id, a.processing_result FROM email_attachments a
                             JOIN email_messages m ON m.id=a.email_message_id
                             WHERE a.company_id=%(c)s AND m.connection_id=%(k)s"""),
            documents=q("SELECT id, doc_type, sha256 FROM documents WHERE company_id=%(c)s"),
            links=q("SELECT document_id, source_id FROM source_links WHERE company_id=%(c)s AND source_kind='EMAIL_ATTACHMENT'"),
            jobs=q("SELECT document_id, kind FROM processing_jobs WHERE company_id=%(c)s"),
        )


def run_until_done(mail, company, connection, provider_factory, *, max_runs=20):
    """Each run is a fresh service + repository, as after a worker restart."""
    totals = dict(messages=0, documents=0, duplicates=0, review=0, rejected=0)
    for run in range(1, max_runs + 1):
        result = mail["Service"](mail["Repo"]()).sync(
            company, connection, provider_factory(), classify=classify, days=30, page_size=50, max_pages=4)
        for key in totals:
            totals[key] += result[key]
        if not result["has_more"]:
            return totals, run
    raise AssertionError("sync did not finish")


def test_thousand_messages_restart_retry_replay_and_disconnect(mail, tenant, other_tenant, client, db):
    company, connection = UUID(tenant.company_id), None
    with db.cursor() as cur:
        cur.execute("""INSERT INTO external_connections(company_id, provider, account_label, consented_by,
                           scopes, readiness)
                       VALUES (%s, 'IMAP', 'qa-fake-mailbox@example.com', %s, '{}', 'MOCK_VERIFIED')
                       RETURNING id""", (tenant.company_id, tenant.admin_id))
        connection = cur.fetchone()[0]
    messages, expect = build_mailbox(mail)
    assert len(messages) == 1000 and len({m.thread_id for m in messages}) == 100
    inner = mail["Mock"](messages)

    # 1) Historical scan with a 429 on the first call and a hard failure on call 3.
    first = FlakyProvider(inner, mail["Err"], retryable_on={1}, fail_on=3)
    with pytest.raises(mail["Err"]):
        mail["Service"](mail["Repo"]()).sync(company, connection, first, classify=classify,
                                             days=30, page_size=50, max_pages=4)
    assert first.closed, "provider must be closed after a failure"
    partial = snapshot(db, tenant.company_id, connection)
    assert len(partial["messages"]) == 50, "exactly the one committed page survives the crash"

    # 2) Resume with new instances (restart), with occasional retryable 429s.
    totals, runs = run_until_done(mail, company, connection,
                                  lambda: FlakyProvider(inner, mail["Err"], retryable_on={2}))
    assert runs >= 5, "bounded pages: 950 remaining messages need several runs"
    after = snapshot(db, tenant.company_id, connection)

    assert len(after["threads"]) == THREADS
    assert len(after["messages"]) == 1000
    assert len(after["attachments"]) == expect["attachments"]
    results = [a[2] for a in after["attachments"]]
    assert results.count("REJECTED") == expect["rejected"]
    assert results.count("PENDING_REVIEW") == expect["review"]
    assert results.count("LINKED") == expect["attachments"] - expect["rejected"] - expect["review"]
    # One canonical document per unique (kind, bytes); forwards link to it.
    assert len(after["documents"]) == len(expect["unique_supported"]) == THREADS
    assert len(after["links"]) == results.count("LINKED") == 2 * THREADS
    assert len({doc for doc, _ in after["links"]}) == THREADS
    assert sorted(after["jobs"]) == sorted((d[0], "EXTRACT") for d in after["documents"])

    # 3) Full historical replay from scratch: nothing new, nothing lost, ids stable.
    with db.cursor() as cur:
        cur.execute("""UPDATE sync_cursors SET cursor_value=NULL, history_start_at=now()-interval '30 days',
                              lease_owner=NULL, lease_until=NULL
                       WHERE company_id=%s AND connection_id=%s AND folder_key='INBOX'""",
                    (tenant.company_id, connection))
    replay, _ = run_until_done(mail, company, connection, lambda: mail["Mock"](messages))
    assert replay["documents"] == 0
    assert replay["duplicates"] == results.count("LINKED")
    assert snapshot(db, tenant.company_id, connection) == after

    # 4) Incremental: one late message arrives; only it is added.
    late_att = mail["Att"]("late-a", "invoice-late.pdf", "application/pdf", PDF + b"\n%qa-late\n")
    late = mail["Msg"]("msg-late", "thr-000", NOW - timedelta(minutes=1), "Late invoice",
                       "supplier0@example.com", ("ap@example.com",), "<late@example.com>", (late_att,))
    inc, _ = run_until_done(mail, company, connection, lambda: mail["Mock"](messages + (late,)))
    assert inc["documents"] == 1
    grown = snapshot(db, tenant.company_id, connection)
    assert len(grown["messages"]) == 1001 and len(grown["threads"]) == THREADS

    # 5) Tenant isolation over the API: the owner sees the inbox, another company does not.
    own = client.get(f"/email/connections/{connection}/messages?limit=5", headers=tenant.headers)
    assert own.status_code == 200, own.text
    assert "msg-" in own.text or "supplier" in own.text
    foreign = client.get(f"/email/connections/{connection}/messages?limit=5", headers=other_tenant.headers)
    assert foreign.status_code in (403, 404) or "supplier" not in foreign.text, foreign.text

    # 6) Disconnect: the next run refuses before touching the mailbox.
    with db.cursor() as cur:
        cur.execute("UPDATE external_connections SET disconnected_at=now() WHERE id=%s", (connection,))
    probe = FlakyProvider(inner, mail["Err"])
    with pytest.raises(mail["Err"], match="CONNECTION_UNAVAILABLE"):
        mail["Service"](mail["Repo"]()).sync(company, connection, probe, classify=classify)
    assert probe.calls == 0
    assert snapshot(db, tenant.company_id, connection) == grown

