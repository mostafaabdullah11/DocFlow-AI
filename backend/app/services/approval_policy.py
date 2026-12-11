
"""Local approval policy; external identity/settings adapters belong to the team."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation


@dataclass(frozen=True)
class ApprovalPolicy:
    default_currency: str = 'EGP'
    dual_threshold: Decimal = Decimal('50000')
    separation_of_duties: bool = True
    default_manager_limit: Decimal = Decimal('10000')


def role_of(user):
    return getattr(user.role, 'value', user.role)


def valid_amount(value):
    return (
        isinstance(value, Decimal)
        and value.is_finite()
        and value >= 0
    )


def decide(
    policy,
    user,
    amount,
    currency,
    risk_level,
    uploader,
    reviewer,
    approvals,
):
    amount_valid = valid_amount(amount)
    threshold_valid = valid_amount(policy.dual_threshold)

    steps = (
        2
        if amount_valid
        and threshold_valid
        and amount >= policy.dual_threshold
        else 1
    )

    final = len(approvals) + 1 >= steps

    foreign = currency != policy.default_currency

    privileged_final = final and (
        steps == 2 or risk_level == 'HIGH'
    )

    roles = (
        ['ADMIN', 'OWNER']
        if foreign or privileged_final
        else ['ADMIN', 'OWNER', 'MANAGER']
    )

    role = role_of(user)

    reason = None

    if role not in ('ADMIN', 'OWNER', 'MANAGER'):
        reason = 'PERMISSION_DENIED'

    elif not amount_valid or not threshold_valid or not currency:
        reason = 'PRECONDITIONS_FAILED'

    elif policy.separation_of_duties and user.id == uploader:
        reason = 'SOD_UPLOADER'

    elif policy.separation_of_duties and user.id == reviewer:
        reason = 'SOD_REVIEWER'

    elif user.id in approvals:
        reason = 'SECOND_APPROVER_MUST_DIFFER'

    elif len(approvals) >= steps:
        reason = 'APPROVAL_COMPLETE'

    elif role == 'MANAGER':

        configured = getattr(user, 'approval_limit', None)

        try:
            limit = Decimal(
                str(
                    policy.default_manager_limit
                    if configured is None
                    else configured
                )
            )

        except (InvalidOperation, ValueError, TypeError):
            limit = None

        if foreign:
            reason = 'ADMIN_REQUIRED_FOREIGN_CURRENCY'

        elif not valid_amount(limit) or amount > limit:
            reason = 'LIMIT_EXCEEDED'

        elif privileged_final:
            reason = (
                'ADMIN_REQUIRED_HIGH_RISK'
                if risk_level == 'HIGH'
                else 'ADMIN_REQUIRED_FINAL_STEP'
            )

    return steps, roles, reason
