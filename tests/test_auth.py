"""Unit tests for authentication, scrypt hashing, and throttling (frs/service/auth.py)."""

import time
import pytest

from frs.service.auth import (
    hash_password,
    verify_password,
    LoginThrottler,
    TokenManager,
    PasswordPolicyError,
)


def test_default_password_rejected():
    with pytest.raises(PasswordPolicyError, match="Default password 'admin' is insecure"):
        hash_password("admin")

    with pytest.raises(PasswordPolicyError, match="at least 8 characters"):
        hash_password("short")


def test_hash_is_not_password_and_verifies():
    raw = "CorrectHorseBattery99!"
    h = hash_password(raw)

    assert h != raw
    assert h.startswith("scrypt$16384$8$1$")
    assert verify_password(raw, h) is True
    assert verify_password("WrongPassword123!", h) is False
    assert verify_password("admin", h) is False


def test_login_lockout_after_failures():
    throttler = LoginThrottler(max_failures=5, lock_duration_s=60.0)
    client = "127.0.0.1"

    # 4 failures: not locked
    for i in range(4):
        locked, rem = throttler.record_failure(client)
        assert locked is False

    # 5th failure: locks out
    locked, rem = throttler.record_failure(client)
    assert locked is True
    assert rem > 55.0

    # Still locked on subsequent check
    is_l, rem2 = throttler.is_locked(client)
    assert is_l is True

    # Success on another client does not clear this client
    throttler.record_success("192.168.1.10")
    is_l, _ = throttler.is_locked(client)
    assert is_l is True

    # Success on this client clears lockout
    throttler.record_success(client)
    is_l, _ = throttler.is_locked(client)
    assert is_l is False


def test_token_expiration():
    mgr = TokenManager(default_ttl_s=1)
    tok = mgr.create_token(ttl_s=1)

    assert mgr.verify_token(tok) is True

    # Wait for expiry
    time.sleep(1.1)
    assert mgr.verify_token(tok) is False

