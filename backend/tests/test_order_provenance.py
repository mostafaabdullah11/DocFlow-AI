
from dataclasses import replace
from decimal import Decimal as D

import pytest

from app.core.exceptions import AppException
from app.services.financial_ledger import Ledger, Line
from app.services.order_views import (
    change_group,
    group_for,
    order_key,
)


def scenario():
    ledger = Ledger()

    for id_, number, kind, qty, gross in (
        ("po-a", "PO-A", "PO", 10, 100),
        ("po-b", "PO-B", "PO", 10, 100),
        ("inv", "INV-1", "INVOICE", 10, 100),
        ("credit", "CN-1", "CREDIT", 1, 10),
    ):
        ledger.register_line(
            Line(
                id_,
                number,
                D(qty),
                D(gross),
                kind=kind,
                tax_identity="TAX",
            ),
            f"manual:{id_}",
        )

    return ledger


def post(
    ledger,
    key,
    invoice,
    order,
    qty,
    gross,
    target=None,
):
    qty = D(qty)
    gross = D(gross)

    reason = "Reviewed financial evidence"
    decision = f"decision:{key}"

    revision = ledger.matching_revision(
        invoice,
        order,
    )

    ledger.review_match(
        decision,
        "CONFIRM",
        "admin",
        invoice,
        order,
        qty,
        gross,
        reason,
        revision,
        target,
    )

    return ledger.post(
        "admin",
        key,
        invoice,
        order,
        qty,
        gross,
        reason,
        target,
        decision,
    )


def test_group_includes_invoice_source_without_double_counting():
    ledger = scenario()

    post(
        ledger,
        "a",
        "inv",
        "po-a",
        5,
        50,
    )

    key = order_key(
        ledger.orders["po-a"]
    )

    before = group_for(
        ledger,
        key,
    )

    assert "manual:inv" in before["references"]

    ledger.register_line(
        replace(
            ledger.invoices["inv"],
            id="email-copy",
        ),
        "email:inv",
    )

    after = group_for(
        ledger,
        key,
    )

    assert (
        after["invoiced"]
        == before["invoiced"]
        == D(50)
    )

    assert "email:inv" in after["references"]

    assert (
        after["revision"]
        != before["revision"]
    )


def test_credit_on_second_order_invalidates_first_order_preview():
    ledger = scenario()

    post(
        ledger,
        "a",
        "inv",
        "po-a",
        5,
        50,
    )

    post(
        ledger,
        "b",
        "inv",
        "po-b",
        5,
        50,
    )

    key = order_key(
        ledger.orders["po-a"]
    )

    before = group_for(
        ledger,
        key,
    )

    post(
        ledger,
        "c",
        "credit",
        "po-b",
        1,
        10,
        "b",
    )

    after = group_for(
        ledger,
        key,
    )

    assert (
        before["linked_invoices"][0]["outstanding"]
        == D(100)
    )

    assert (
        after["linked_invoices"][0]["outstanding"]
        == D(90)
    )

    assert (
        after["invoiced"]
        == before["invoiced"]
        == D(50)
    )

    assert (
        after["revision"]
        != before["revision"]
    )

    changes = {
        "po-a": {
            "quantity": D(12),
            "gross": D(120),
            "net": D(120),
            "tax": D(0),
            "discount": D(0),
        }
    }

    with pytest.raises(AppException) as exc:
        change_group(
            ledger,
            key,
            before["revision"],
            changes,
            False,
            "admin",
            "Reviewed amendment",
        )

    assert exc.value.code == "CONFLICT"


def test_cancel_preserves_tax_components_in_each_version():
    ledger = Ledger()

    ledger.register_line(
        Line(
            "po",
            "PO-X",
            D(10),
            D(110),
            kind="PO",
            net=D(100),
            tax=D(10),
            discount=D(5),
            tax_identity="TAX",
        ),
        "manual:po",
    )

    key = order_key(
        ledger.orders["po"]
    )

    before = group_for(
        ledger,
        key,
    )

    changes = {
        "po": {
            "quantity": D(12),
            "gross": D(132),
            "net": D(120),
            "tax": D(12),
            "discount": D(6),
        }
    }

    amended, _ = change_group(
        ledger,
        key,
        before["revision"],
        changes,
        False,
        "admin",
        "Reviewed amendment",
    )

    revision = group_for(
        amended,
        key,
    )["revision"]

    cancelled, _ = change_group(
        amended,
        key,
        revision,
        {},
        True,
        "admin",
        "Reviewed cancellation",
    )

    history = cancelled.history("po")

    assert [
        version.action
        for version in history
    ] == [
        "ORIGINAL",
        "AMEND",
        "CANCEL",
    ]

    assert [
        (
            version.net,
            version.tax,
            version.discount,
        )
        for version in history
    ] == [
        (D(100), D(10), D(5)),
        (D(120), D(12), D(6)),
        (D(120), D(12), D(6)),
    ]

    assert (
        group_for(cancelled, key)["order_status"]
        == "CANCELLED"
    )

    assert (
        group_for(amended, key)["order_status"]
        == "ACTIVE"
    )
