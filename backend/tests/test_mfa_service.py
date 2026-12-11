from uuid import uuid4

import pytest

from app.services.mfa_service import InMemoryMFAService, MFAError, totp


def test_rfc6238_known_vector():
    # RFC 6238 SHA1 8-digit vector reduced to the last 6 digits.
    assert totp("GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ", timestamp=59) == "287082"


def test_setup_challenge_verify_and_replay_rejected():
    store = InMemoryMFAService()
    user, company = uuid4(), uuid4()
    secret, uri = store.begin_setup(user, "user@example.com", now=1000)
    assert uri.startswith("otpauth://totp/")
    assert not store.enabled(user)
    store.finish_setup(user, totp(secret, timestamp=1000), now=1000)
    assert store.enabled(user)
    challenge = store.create_challenge(user, company, now=1030)
    with pytest.raises(MFAError):
        store.complete_challenge(challenge, totp(secret, timestamp=1000), now=1030)
    assert store.complete_challenge(challenge, totp(secret, timestamp=1060), now=1060) == (user, company)
    with pytest.raises(MFAError):
        store.complete_challenge(challenge, totp(secret, timestamp=1090), now=1090)


def test_challenge_expiry_and_attempt_limit():
    store = InMemoryMFAService()
    user, company = uuid4(), uuid4()
    secret, _ = store.begin_setup(user, "u@e.test", now=1000)
    store.finish_setup(user, totp(secret, timestamp=1000), now=1000)
    challenge = store.create_challenge(user, company, now=1100)
    for _ in range(5):
        with pytest.raises(MFAError):
            store.complete_challenge(challenge, "999999", now=1130)
    with pytest.raises(MFAError):
        store.complete_challenge(challenge, totp(secret, timestamp=1130), now=1130)
    expired = store.create_challenge(user, company, now=2000)
    with pytest.raises(MFAError):
        store.complete_challenge(expired, totp(secret, timestamp=2310), now=2310)


def test_disable_requires_fresh_code():
    store = InMemoryMFAService()
    user = uuid4()
    secret, _ = store.begin_setup(user, "u@e.test", now=1000)
    store.finish_setup(user, totp(secret, timestamp=1000), now=1000)
    with pytest.raises(MFAError):
        store.disable(user, totp(secret, timestamp=1000), now=1000)
    store.disable(user, totp(secret, timestamp=1060), now=1060)
    assert not store.enabled(user)


def test_setup_expires():
    store = InMemoryMFAService()
    user = uuid4()
    secret, _ = store.begin_setup(user, "u@e.test", now=1000)
    with pytest.raises(MFAError):
        store.finish_setup(user, totp(secret, timestamp=1600), now=1600)
