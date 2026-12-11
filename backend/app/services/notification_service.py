"""Local notification adapter. All callers must hold the workspace transaction lock."""
from uuid import uuid4

from app.services.workspace_service import now

CODES = frozenset(f'N{i}' for i in range(1, 11))
ORDER_CODES = frozenset({'PO_CHANGED', 'PO_CANCELLED', 'ORDER_EXCEPTION'})


def emit(state, recipients, document_id, code, title, event_key):
    if code not in CODES | ORDER_CODES or not event_key:
        raise ValueError('Invalid notification event contract')
    for recipient in set(recipients) - {None}:
        key = (recipient, document_id, code, event_key)
        if key in state.notification_keys:
            continue
        state.notification_keys.add(key)
        if code != 'N9' and code in state.notification_preferences.get(recipient, set()):
            continue
        state.notifications.append({'id': uuid4(), 'recipient': recipient, 'document_id': document_id,
                                    'code': code, 'title': title, 'read': False, 'at': now()})