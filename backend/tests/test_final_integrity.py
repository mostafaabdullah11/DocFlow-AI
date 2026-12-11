
"""Independent regression tests for approval and canonical source boundaries."""

from copy import deepcopy
from dataclasses import replace
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from app.core.exceptions import AppException
from app.services.approval_policy import ApprovalPolicy, decide
from app.services.financial_ledger import Ledger, Line


@pytest.mark.parametrize(
    'reverse_order',
    [False, True],
)
def test_source_cannot_move_between_canonical_lines(reverse_order):

    ledger = Ledger()

    first = Line(
        'a',
        'INV-A',
        D(1),
        D(10),
        tax_identity='TAX',
    )

    second = replace(
        first,
        id='b',
        number='INV-B',
    )

    entries = [
        (first, 'manual:a'),
        (second, 'email:b'),
    ]

    for line, source in (
        reversed(entries)
        if reverse_order
        else entries
    ):
        ledger.register_line(line, source)

    before = deepcopy(ledger.snapshot())

    with pytest.raises(AppException) as exc:

        ledger.register_line(
            replace(first, id='copy-a'),
            'email:b',
        )

    assert exc.value.code == 'SOURCE_CONFLICT'

    assert ledger.snapshot() == before

    assert ledger.register_line(
        replace(first, id='copy-a'),
        'eta:a',
    ) == 'a'

    assert ledger.register_line(
        replace(first, id='copy-a'),
        'eta:a',
    ) == 'a'

    assert ledger.sources['a'] == (
        'manual:a',
        'eta:a',
    )


@pytest.mark.parametrize(
    'limit',
    [
        'NaN',
        'Infinity',
        '-Infinity',
        'bad',
        D(-1),
    ],
)
def test_invalid_manager_limit_denies_approval(limit):

    user = SimpleNamespace(
        id='manager',
        role='MANAGER',
        approval_limit=limit,
    )

    result = decide(
        ApprovalPolicy(),
        user,
        D(100),
        'EGP',
        'LOW',
        'uploader',
        'reviewer',
        [],
    )

    assert result[2] == 'LIMIT_EXCEEDED'


@pytest.mark.parametrize(
    'amount',
    [
        None,
        D('NaN'),
        D('Infinity'),
        D(-1),
    ],
)
def test_invalid_document_amount_denies_privileged_approval(amount):

    user = SimpleNamespace(
        id='admin',
        role='ADMIN',
    )

    result = decide(
        ApprovalPolicy(),
        user,
        amount,
        'EGP',
        'LOW',
        'uploader',
        'reviewer',
        [],
    )

    assert result[2] == 'PRECONDITIONS_FAILED'


def test_foreign_currency_never_lists_manager_as_eligible():

    user = SimpleNamespace(
        id='admin',
        role='ADMIN',
    )

    steps, roles, denial = decide(
        ApprovalPolicy(),
        user,
        D(50000),
        'USD',
        'LOW',
        'uploader',
        'reviewer',
        [],
    )

    assert steps == 2

    assert roles == ['ADMIN', 'OWNER']

    assert denial is None
