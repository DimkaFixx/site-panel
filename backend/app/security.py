import hashlib
import re
import secrets
import time
from collections import defaultdict, deque
from urllib.parse import urlsplit, urlunsplit

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, VerifyMismatchError

from .config import settings

_ph = PasswordHasher()


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _ph.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, Exception):
        return False


def generate_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


_SLUG_RE = re.compile(r"^[a-z0-9-]{1,40}$")
_BRANCH_RE = re.compile(r"^[A-Za-z0-9._/@+-]{1,120}$")
_SERVICE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def is_valid_slug(slug: str) -> bool:
    return bool(_SLUG_RE.match(slug))


def is_valid_service_name(name: str) -> bool:
    return bool(_SERVICE_RE.match(name or ""))


def redact_url(url: str) -> str:
    """Mask a password embedded in a URL: scheme://user:pass@host -> scheme://user:***@host."""
    if not url or "@" not in url:
        return url
    try:
        parsed = urlsplit(url)
    except ValueError:
        return url
    if not parsed.password:
        return url
    userinfo, sep, host = parsed.netloc.rpartition("@")
    if not sep:
        return url
    user = userinfo.split(":", 1)[0]
    netloc = f"{user}:***@{host}" if user else f"***@{host}"
    return urlunsplit(
        (parsed.scheme, netloc, parsed.path, parsed.query, parsed.fragment)
    )


def slugify(value: str) -> str:
    value = value.strip().lower()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    value = value.strip("-")
    return value[:40]


_REPO_PREFIXES = ("https://", "http://", "ssh://", "git://")
_SSH_REPO_RE = re.compile(r"^[A-Za-z0-9._-]+@[A-Za-z0-9._-]+:[^\s]+$")


def is_valid_repo_url(url: str) -> bool:
    url = (url or "").strip()
    if not url or any(ch.isspace() for ch in url):
        return False
    if url.startswith("-"):
        return False
    if url.startswith(_REPO_PREFIXES):
        return "://" in url and len(url.split("://", 1)[1]) > 0
    return bool(_SSH_REPO_RE.match(url))


def is_valid_branch(branch: str) -> bool:
    if not _BRANCH_RE.match(branch):
        return False
    if ".." in branch or branch.startswith("-") or branch.endswith("/"):
        return False
    return True


class LoginRateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def _prune(self, key: str, now: float) -> None:
        window = settings.rate_limit_window
        q = self._hits[key]
        while q and q[0] < now - window:
            q.popleft()

    def is_blocked(self, key: str) -> bool:
        now = time.time()
        self._prune(key, now)
        return len(self._hits[key]) >= settings.rate_limit_attempts

    def register_failure(self, key: str) -> None:
        now = time.time()
        self._prune(key, now)
        self._hits[key].append(now)

    def reset(self, key: str) -> None:
        self._hits.pop(key, None)


login_limiter = LoginRateLimiter()
