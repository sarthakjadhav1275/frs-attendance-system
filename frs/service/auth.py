"""Authentication and security module: salted scrypt hashing, login throttling, and token expiry.

Follows T7 requirements:
- Salted scrypt password hashing using standard library hashlib.scrypt (n=2**14, r=8, p=1, 16-byte random salt).
- Rejects default password 'admin'.
- In-memory login throttling: lock client for 60s after 5 failures.
- Ephemeral cryptographic session tokens with UTC expiration.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

if TYPE_CHECKING:  # pragma: no cover - typing only, avoids a runtime import cycle
    from frs.service.db import Account, Database


#: Ordered access levels. A route requiring ``admin`` also admits ``superadmin``.
ROLE_RANK: Dict[str, int] = {"viewer": 1, "admin": 2, "superadmin": 3}


def role_at_least(role: Optional[str], minimum: str) -> bool:
    """Return ``True`` when ``role`` meets or exceeds ``minimum``.

    Unknown or missing roles always fail closed.
    """
    return ROLE_RANK.get(role or "", 0) >= ROLE_RANK.get(minimum, 99)


@dataclass(frozen=True)
class Principal:
    """The authenticated caller behind a request."""

    account_id: str
    label: str
    role: str

    def at_least(self, minimum: str) -> bool:
        """Whether this principal meets the required access level."""
        return role_at_least(self.role, minimum)


def hash_session_token(token: str) -> str:
    """Return the SHA-256 digest stored for a session token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class AuthError(Exception):
    """Raised for authentication failures."""
    pass


class PasswordPolicyError(AuthError):
    """Raised when password violates security requirements."""
    pass


class AccountLockedError(AuthError):
    """Raised when account is temporarily locked due to repeated failures."""
    def __init__(self, retry_after: float):
        super().__init__(f"Account locked due to repeated failures. Retry after {int(retry_after)} seconds.")
        self.retry_after = retry_after


def hash_password(password: str, salt: Optional[bytes] = None) -> str:
    """Hash password using standard library hashlib.scrypt."""
    if not password or password.strip() == "admin":
        raise PasswordPolicyError("Default password 'admin' is insecure and rejected.")
    if len(password) < 8:
        raise PasswordPolicyError("Password must be at least 8 characters long.")

    if salt is None:
        salt = secrets.token_bytes(16)

    n, r, p = 16384, 8, 1
    key = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, maxmem=0)
    return f"scrypt${n}${r}${p}${salt.hex()}${key.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify password against stored scrypt hash."""
    if not password or not stored_hash:
        return False
    # Explicitly reject 'admin' default password
    if password.strip() == "admin" or stored_hash.strip() == "admin":
        return False

    if not stored_hash.startswith("scrypt$"):
        # Plaintext or unknown format is strictly rejected
        return False

    try:
        parts = stored_hash.split("$")
        if len(parts) != 6:
            return False
        _, n_str, r_str, p_str, salt_hex, key_hex = parts
        n, r, p = int(n_str), int(r_str), int(p_str)
        salt = bytes.fromhex(salt_hex)
        expected_key = bytes.fromhex(key_hex)

        computed = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, maxmem=0)
        return hmac.compare_digest(computed, expected_key)
    except Exception:
        return False


class LoginThrottler:
    """In-memory rate limiter to mitigate brute-force password guessing."""

    def __init__(self, max_failures: int = 5, lock_duration_s: float = 60.0):
        self.max_failures = max_failures
        self.lock_duration_s = lock_duration_s
        self._failures: Dict[str, List[float]] = {}
        self._lockouts: Dict[str, float] = {}  # client -> locked_until_ts

    def is_locked(self, client_id: str) -> Tuple[bool, float]:
        """Check if client is locked out. Returns (is_locked, seconds_remaining)."""
        now = time.time()
        locked_until = self._lockouts.get(client_id, 0.0)
        if now < locked_until:
            return True, locked_until - now

        if client_id in self._lockouts:
            del self._lockouts[client_id]
        return False, 0.0

    def record_failure(self, client_id: str) -> Tuple[bool, float]:
        """Record login failure; locks out if max_failures reached."""
        now = time.time()
        is_locked, remaining = self.is_locked(client_id)
        if is_locked:
            return True, remaining

        # Prune failures older than lock_duration_s
        window_start = now - self.lock_duration_s
        history = [t for t in self._failures.get(client_id, []) if t > window_start]
        history.append(now)
        self._failures[client_id] = history

        if len(history) >= self.max_failures:
            self._lockouts[client_id] = now + self.lock_duration_s
            self._failures.pop(client_id, None)
            return True, self.lock_duration_s

        return False, 0.0

    def record_success(self, client_id: str) -> None:
        """Clear failures upon successful authentication."""
        self._failures.pop(client_id, None)
        self._lockouts.pop(client_id, None)


class TokenManager:
    """Manages ephemeral cryptographic session tokens with expiration."""

    def __init__(self, default_ttl_s: int = 3600):
        self.default_ttl_s = default_ttl_s
        self._tokens: Dict[str, float] = {}  # token -> expires_at

    def create_token(self, ttl_s: Optional[int] = None) -> str:
        """Generate a secure session token."""
        self._prune_expired()
        token = secrets.token_urlsafe(32)
        ttl = ttl_s if ttl_s is not None else self.default_ttl_s
        self._tokens[token] = time.time() + ttl
        return token

    def verify_token(self, token: str) -> bool:
        """Verify that token exists and is not expired."""
        if not token:
            return False
        expires_at = self._tokens.get(token)
        if expires_at is None:
            return False
        if time.time() > expires_at:
            del self._tokens[token]
            return False
        return True

    def revoke_token(self, token: str) -> None:
        """Revoke a token immediately."""
        self._tokens.pop(token, None)

    def _prune_expired(self) -> None:
        now = time.time()
        expired = [t for t, exp in self._tokens.items() if now > exp]
        for t in expired:
            del self._tokens[t]


class SessionManager:
    """DB-backed sessions so a restart does not log everyone out.

    Only a SHA-256 digest of each token is persisted. The role and ``active``
    flag are read from the database on every request, so demoting or disabling
    an account takes effect immediately rather than at token expiry.
    """

    def __init__(self, db: "Database", default_ttl_s: int = 3600) -> None:
        self.db = db
        self.default_ttl_s = default_ttl_s

    def create_session(self, account: "Account", ttl_s: Optional[int] = None) -> str:
        """Create a session for ``account`` and return the raw token."""
        from frs.service.db import SessionRecord

        self.db.purge_expired_sessions()
        token = secrets.token_urlsafe(32)
        now = datetime.now(timezone.utc)
        expires = now + timedelta(seconds=ttl_s or self.default_ttl_s)
        self.db.create_session(
            SessionRecord(
                token_hash=hash_session_token(token),
                account_id=account.id,
                created_at=now.isoformat(),
                expires_at=expires.isoformat(),
            )
        )
        return token

    def create_token(self, ttl_s: Optional[int] = None) -> str:
        """Create a superadmin session. Test and bootstrap helper."""
        account = self.db.get_primary_superadmin()
        if account is None:
            raise AuthError("No superadmin account exists")
        return self.create_session(account, ttl_s=ttl_s)

    def resolve(self, token: str) -> Optional[Principal]:
        """Return the principal for ``token``, or ``None`` if invalid."""
        if not token:
            return None
        record = self.db.get_session(hash_session_token(token))
        if record is None:
            return None
        if record["expires_at"] <= datetime.now(timezone.utc).isoformat():
            self.db.delete_session(record["token_hash"])
            return None
        if not record["active"]:
            return None
        return Principal(
            account_id=record["account_id"],
            label=record["label"],
            role=record["role"],
        )

    def verify_token(self, token: str) -> bool:
        """Whether ``token`` resolves to an active session."""
        return self.resolve(token) is not None

    def revoke_token(self, token: str) -> None:
        """Revoke one session immediately."""
        if token:
            self.db.delete_session(hash_session_token(token))

    def revoke_account_sessions(
        self, account_id: str, keep_token: Optional[str] = None
    ) -> int:
        """Revoke every session for an account, optionally sparing one token."""
        keep_hash = hash_session_token(keep_token) if keep_token else None
        return self.db.delete_sessions_for_account(account_id, keep_hash)

    def purge_expired(self) -> int:
        """Delete expired sessions."""
        return self.db.purge_expired_sessions()

    def clear(self) -> None:
        """Delete every session. Used by tests and factory reset."""
        with self.db._connect() as conn:
            conn.execute("DELETE FROM session")
            conn.commit()


