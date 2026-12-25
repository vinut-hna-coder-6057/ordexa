import os
import re
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt

from app.config import load_environment


load_environment()


ALGORITHM = "HS256"
ISSUER = "ordexa"
AUDIENCE = "ordexa-api"


def jwt_secret() -> str:
    secret = os.getenv("ORDEXA_JWT_SECRET")
    if not secret or len(secret) < 32 or _is_weak_secret(secret):
        raise RuntimeError(
            "ORDEXA_JWT_SECRET must be a non-placeholder, high-entropy secret "
            "with at least 32 characters"
        )
    return secret


def _is_weak_secret(secret: str) -> bool:
    normalized = secret.casefold().strip()
    placeholders = (
        "changeme", "change-me", "your-secret", "replace-me", "example",
        "development", "default-secret", "jwt-secret", "password", "secret",
        "test-only", "test-secret",
    )
    if any(marker in normalized for marker in placeholders):
        return True
    if len(set(normalized)) <= 4:
        return True
    if re.fullmatch(r"(.)\1+", normalized):
        return True
    if any(
        normalized in sequence * 4
        for sequence in ("0123456789", "1234567890", "abcdefghijklmnopqrstuvwxyz")
    ):
        return True
    return False


# Generate once and configure the same value in Commerce, Agent, and MCP:
# [Convert]::ToBase64String([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))


def create_access_token(user_id: str, expires_minutes: int | None = None) -> str:
    lifetime = expires_minutes or int(os.getenv("ORDEXA_ACCESS_TOKEN_EXPIRE_MINUTES", "60"))
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "iat": now,
        "exp": now + timedelta(minutes=lifetime),
        "jti": str(uuid4()),
        "iss": ISSUER,
        "aud": AUDIENCE,
    }
    return jwt.encode(payload, jwt_secret(), algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict:
    return jwt.decode(
        token,
        jwt_secret(),
        algorithms=[ALGORITHM],
        issuer=ISSUER,
        audience=AUDIENCE,
        options={"require": ["sub", "iat", "exp", "jti"]},
    )
