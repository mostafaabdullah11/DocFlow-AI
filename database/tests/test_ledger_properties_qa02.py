"""QA-02-Q: property-style invariants of the reconciliation ledger.

Each seed generates a different sequence of partial invoices, credit notes, a
replayed event and an unmatched invoice against one 500,000 EGP PO line. After
every step the production views must agree with (a) an independent Decimal
model kept by the test and (b) a raw recomputation from ``reconciliation_events``
that does not use any view. ``hypothesis`` is not a project dependency, so the
generator is a seeded ``random.Random``: every failure is reproducible from its
seed (shown in the test id).
"""
import random
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from uuid import uuid4

import pytest

from conftest import mkdoc, mkinvoice, require_failure
from test_finance_ledger_v2 import build_po, post_invoice

ORDERED = Decimal("500000.00")
UNIT = Decimal("100000")  # unit price of the PO line built by build_po (5 × 100,000)


def post_credit(db, company, user, version, po_line, invoice, amount, key):
    doc = mkdoc(db, company, user, kind="CREDIT_NOTE", status="APPROVED", approved_by=user,
                approved_at=datetime.now(timezone.utc))
    credit = db.execute("INSERT INTO credit_notes(company_id,document_id,source_invoice_id,currency,total_amount) "
                        "VALUES(%s,%s,%s,'EGP',%s) RETURNING id", (company, doc, invoice, amount)).fetchone()[0]
    qty = amount / UNIT
    cline = db.execute("INSERT INTO credit_note_lines(company_id,credit_note_id,line_no,quantity,net_amount) "
                       "VALUES(%s,%s,1,%s,%s) RETURNING id", (company, credit, qty, amount)).fetchone()[0]
    decision = db.execute("INSERT INTO matching_decisions(company_id,invoice_id,po_version_id,decision,actor_user_id,"
                          "document_revision,idempotency_key) VALUES(%s,%s,%s,'CONFIRM',%s,1,%s) RETURNING id",
                          (company, invoice, version, user, key + "-decision")).fetchone()[0]
    allocation = db.execute(
        "INSERT INTO invoice_po_line_allocations(company_id,credit_note_line_id,po_version_line_id,"
        "matching_decision_id,state,quantity,uom,net_amount,gross_amount,currency,authorized_by,authorized_at,"
        "idempotency_key) VALUES(%s,%s,%s,%s,'POSTED',%s,'EA',%s,%s,'EGP',%s,now(),%s) RETURNING id",
        (company, cline, po_line, decision, qty, amount, amount, user, key + "-alloc")).fetchone()[0]
    db.execute("INSERT INTO reconciliation_events(company_id,source_event_id,po_version_id,allocation_id,event_kind,"
               "signed_quantity,signed_net,signed_gross,currency,actor_user_id,correlation_id) "
               "VALUES(%s,%s,%s,%s,'CREDIT',%s,%s,%s,'EGP',%s,%s)",
               (company, key + "-event", version, allocation, -qty, -amount, -amount, user, uuid4()))


def raw_invoiced(db, version):
    """Independent recomputation straight from the immutable ledger rows."""
    return db.execute("SELECT COALESCE(sum(signed_gross),0) FROM reconciliation_events WHERE po_version_id=%s",
                      (version,)).fetchone()[0]


def check(db, version, model_invoiced, outstanding):
    ordered, invoiced, remaining, progress = db.execute(
        "SELECT ordered_gross,invoiced_gross,remaining_gross,invoicing_progress FROM v_po_balance "
        "WHERE po_version_id=%s", (version,)).fetchone()
    assert ordered == ORDERED
    assert invoiced == model_invoiced == raw_invoiced(db, version)
    assert remaining == ORDERED - model_invoiced
    assert progress == (model_invoiced / ORDERED).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    for invoice, expected in outstanding.items():
        shown = db.execute("SELECT outstanding_gross FROM v_invoice_outstanding WHERE invoice_id=%s",
                           (invoice,)).fetchone()[0]
        assert shown == expected, (invoice, shown, expected)


@pytest.mark.parametrize("seed", range(1, 21))
def test_random_ledger_sequences_keep_views_equal_to_raw_ledger(db, tenants, seed):
    rng = random.Random(seed)
    company, user, _po, version, line = build_po(db, tenants)
    invoiced = Decimal("0.00")
    outstanding = {}
    replayable = None
    for step in range(rng.randint(2, 6)):
        key = f"qa02q-{seed}-{step}-{uuid4().hex[:6]}"
        if outstanding and rng.random() < 0.35:
            invoice = rng.choice(sorted(outstanding))
            if outstanding[invoice] >= Decimal("1000.00"):
                amount = Decimal(rng.randint(1, int(outstanding[invoice] / 1000))) * 1000
                post_credit(db, company, user, version, line, invoice, amount, key)
                invoiced -= amount
                outstanding[invoice] -= amount
        else:
            amount = Decimal(rng.randint(1, 200)) * 1000          # 1,000 … 200,000 EGP
            invoice, sql, params = post_invoice(db, company, user, version, line, amount, key)
            invoiced += amount
            outstanding[invoice] = amount
            replayable = (sql, params)
        check(db, version, invoiced, outstanding)

    # A replayed ledger event (same source_event_id) is refused and changes nothing.
    if replayable:
        require_failure(db, *replayable, "23505")
        check(db, version, invoiced, outstanding)

    # An invoice that was never allocated does not count toward the PO balance.
    unmatched_doc = mkdoc(db, company, user, status="APPROVED", approved_by=user,
                          approved_at=datetime.now(timezone.utc))
    mkinvoice(db, company, unmatched_doc, total_amount="99999.00", currency="EGP")
    check(db, version, invoiced, outstanding)

    # Posted ledger rows are immutable.
    require_failure(db, "UPDATE reconciliation_events SET signed_gross = signed_gross + 1 WHERE po_version_id=%s",
                    (version,))
    check(db, version, invoiced, outstanding)


def test_cross_currency_allocation_is_rejected(db, tenants):
    company, user, _po, version, line = build_po(db, tenants)
    doc = mkdoc(db, company, user, status="APPROVED", approved_by=user, approved_at=datetime.now(timezone.utc))
    invoice = mkinvoice(db, company, doc, total_amount="1000.00", currency="USD")
    item = db.execute("INSERT INTO invoice_items(company_id,invoice_id,line_no,description,quantity,unit_price,line_total) "
                      "VALUES(%s,%s,1,'Steel gates',0.01,100000,1000) RETURNING id", (company, invoice)).fetchone()[0]
    decision = db.execute("INSERT INTO matching_decisions(company_id,invoice_id,po_version_id,decision,actor_user_id,"
                          "document_revision,idempotency_key) VALUES(%s,%s,%s,'CONFIRM',%s,1,'fx-decision') RETURNING id",
                          (company, invoice, version, user)).fetchone()[0]
    require_failure(db, "INSERT INTO invoice_po_line_allocations(company_id,invoice_item_id,po_version_line_id,"
                        "matching_decision_id,state,quantity,uom,net_amount,gross_amount,currency,authorized_by,"
                        "authorized_at,idempotency_key) VALUES(%s,%s,%s,%s,'POSTED',0.01,'EA',1000,1000,'USD',%s,now(),"
                        "'fx-alloc')", (company, item, line, decision, user))
    check(db, version, Decimal("0.00"), {})


def test_fixed_assignment_example_with_credit(db, tenants):
    """§QA-02-Q fixed example: 500k PO, 150k + 200k invoices, then a 50k credit."""
    company, user, _po, version, line = build_po(db, tenants)
    first, _, _ = post_invoice(db, company, user, version, line, Decimal("150000.00"), "fixed-150")
    second, _, _ = post_invoice(db, company, user, version, line, Decimal("200000.00"), "fixed-200")
    check(db, version, Decimal("350000.00"), {first: Decimal("150000.00"), second: Decimal("200000.00")})
    assert db.execute("SELECT invoicing_progress FROM v_po_balance WHERE po_version_id=%s",
                      (version,)).fetchone()[0] == Decimal("0.7000")
    post_credit(db, company, user, version, line, second, Decimal("50000.00"), "fixed-credit")
    check(db, version, Decimal("300000.00"), {first: Decimal("150000.00"), second: Decimal("150000.00")})
    assert db.execute("SELECT remaining_gross FROM v_po_balance WHERE po_version_id=%s",
                      (version,)).fetchone()[0] == Decimal("200000.00")
