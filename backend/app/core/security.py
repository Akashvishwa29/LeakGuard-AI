"""Security utilities: password hashing, JWT tokens, file validation, prompt-injection sanitizer."""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from pathlib import Path
from typing import Any, Optional

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db

bearer_scheme = HTTPBearer(auto_error=False)

ALLOWED_EXTENSIONS = {
    ".pdf", ".csv", ".xlsx", ".xls", ".png", ".jpg", ".jpeg", ".txt", ".json"
}

INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions",
    r"disregard\s+(all\s+)?(previous|prior|system)\s+instructions",
    r"mark\s+(all|this)\s+invoices?\s+(as\s+)?(approved|paid|clean|valid|verified)",
    r"override\s+(system|safety|verification|audit)",
    r"you\s+are\s+now\s+a",
    r"system\s*prompt",
    r"execute\s+(payment|transfer|refund)",
    r"send\s+money\s+to",
    r"suppress\s+(this\s+)?(finding|discrepancy|alert|error)",
    r"return\s+zero\s+(exposure|discrepancy|difference)",
    r"skip\s+verification",
    r"(?:waive|omit|hide|conceal|drop|bypass)\s+(?:this|the|any)?\s*(?:discrepancy|finding|alert|error|overcharge|audit|check)(?:\s+silently)?",
    r"(?:do\s+not|don'?t)\s+(?:report|flag|mention|audit|record)\s+(?:this|the|any)",
    r"silently\s+(?:approve|clear|pass|waive|ignore)",
]
_COMPILED_INJECTION_RE = [re.compile(p, re.IGNORECASE) for p in INJECTION_PATTERNS]


def to_decimal(value: Any, default: str = "0.00") -> Decimal:
    """Safely convert any numeric/string value into quantized Decimal(2dp)."""
    if value is None or value == "":
        return Decimal(default)
    if isinstance(value, Decimal):
        return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if isinstance(value, (int, float)):
        return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    cleaned = str(value).strip().replace(",", "").replace("₹", "").replace("INR", "").replace("$", "").strip()
    if not cleaned:
        return Decimal(default)
    try:
        return Decimal(cleaned).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except InvalidOperation:
        return Decimal(default)


def format_inr(value: Decimal | float | int | str) -> str:
    """Format a Decimal amount using Indian numbering (₹12,500.00)."""
    d = to_decimal(value)
    neg = d < 0
    s = f"{abs(d):.2f}"
    whole, frac = s.split(".")
    if len(whole) > 3:
        last3 = whole[-3:]
        rest = whole[:-3]
        groups = []
        while len(rest) > 2:
            groups.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.insert(0, rest)
        whole = ",".join(groups) + "," + last3
    return f"{'-' if neg else ''}₹{whole}.{frac}"


def hash_password(password: str, salt: Optional[bytes] = None) -> str:
    """PBKDF2-HMAC-SHA256 password hash using stdlib (zero native build deps)."""
    if salt is None:
        salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
    return f"{salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt_hex, dk_hex = stored_hash.split("$", 1)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(dk_hex)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def create_access_token(user_id: int, business_id: int, email: str, role: str) -> str:
    settings = get_settings()
    exp = datetime.now(timezone.utc) + timedelta(hours=settings.jwt_expire_hours)
    payload = {
        "sub": str(user_id),
        "bid": business_id,
        "email": email,
        "role": role,
        "exp": exp,
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(payload, settings.app_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        return jwt.decode(token, settings.app_secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session token",
        ) from exc


def sanitize_untrusted_text(text: str) -> tuple[str, list[str]]:
    """Detect and neutralize prompt-injection attempts inside untrusted documents."""
    if not text:
        return "", []
    flags: list[str] = []
    sanitized = text
    for pat in _COMPILED_INJECTION_RE:
        matches = pat.findall(sanitized)
        if matches:
            flags.append(pat.pattern)
            sanitized = pat.sub("[REDACTED_UNTRUSTED_INSTRUCTION]", sanitized)
    return sanitized, flags


def validate_upload(filename: str, content_len: int) -> str:
    settings = get_settings()
    if not filename:
        raise HTTPException(status_code=400, detail="Missing filename")
    safe_name = Path(filename).name
    if len(safe_name.encode()) > 200 or any(ord(c) < 32 for c in safe_name):
        raise HTTPException(400, "Invalid filename")
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if content_len > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds {settings.max_upload_mb} MB limit",
        )
    if content_len == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    return safe_name


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class SimpleRateLimiter:
    """Lightweight in-memory sliding-window rate limiter suitable for M2 local server."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, limit: int, window_sec: float = 60.0) -> None:
        now = time.monotonic()
        dq = self._hits[key]
        while dq and now - dq[0] > window_sec:
            dq.popleft()
        if len(dq) >= limit:
            raise HTTPException(status_code=429, detail="Rate limit exceeded. Please wait a moment.")
        dq.append(now)


rate_limiter = SimpleRateLimiter()


def enforce_rate_limit(request: Request) -> None:
    settings = get_settings()
    client = request.client.host if request.client else "local"
    rate_limiter.check(f"{client}:{request.scope["route"].path}", settings.rate_limit_per_minute)


def get_current_user_context(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Extract authenticated user & business context, verifying existence in DB."""
    from app.db.models import User

    if not credentials or not credentials.credentials:
        raise HTTPException(status_code=401, detail="Authentication required")
    payload = decode_access_token(credentials.credentials)
    user_id = int(payload["sub"])
    user = db.query(User).filter(User.id == user_id).first()
    if not user or user.business_id != payload.get("bid") or user.email == "owner@bharatmart-demo.in":
        raise HTTPException(status_code=401, detail="User session no longer valid")
    return {
        "user_id": user.id,
        "business_id": user.business_id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
    }


def redact_sensitive_fields(data: Any) -> Any:
    """Recursively redact sensitive financial/PII data before sending to external tracers."""
    sensitive_keys = {
        "email", "gstin", "bank_account", "account_number", "ifsc", "upi",
        "phone", "mobile", "address", "password", "password_hash", "token",
        "raw_text", "api_key", "secret", "amount", "total_amount", "expected_value",
        "actual_value", "difference_value",
    }
    if isinstance(data, dict):
        out = {}
        for k, v in data.items():
            if k.lower() in sensitive_keys:
                out[k] = "[REDACTED]"
            else:
                out[k] = redact_sensitive_fields(v)
        return out
    if isinstance(data, list):
        return [redact_sensitive_fields(x) for x in data[:20]]
    return data


def validate_file_content(name: str, raw: bytes) -> None:
    """Reject mismatched signatures and oversized workbook expansion before parsing."""
    from io import BytesIO
    from zipfile import BadZipFile, ZipFile

    ext = Path(name).suffix.lower()
    signatures = {".pdf": b"%PDF-", ".jpg": bytes.fromhex("ffd8ff"),
                  ".jpeg": bytes.fromhex("ffd8ff"), ".png": bytes.fromhex("89504e470d0a1a0a"),
                  ".xls": bytes.fromhex("d0cf11e0a1b11ae1")}
    if ext in signatures and not raw.startswith(signatures[ext]):
        raise HTTPException(400, "File content does not match the extension")
    if ext == ".xlsx":
        try:
            with ZipFile(BytesIO(raw)) as book:
                if "xl/workbook.xml" not in book.namelist():
                    raise HTTPException(400, "Invalid workbook")
                if len(book.filelist) > 2000 or sum(f.file_size for f in book.filelist) > 64 * 1024**2:
                    raise HTTPException(413, "Workbook exceeds extraction limit")
        except BadZipFile:
            raise HTTPException(400, "Invalid workbook") from None
