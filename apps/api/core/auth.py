import hashlib
import hmac
import secrets
from datetime import timedelta

from jose import JWTError, jwt

from core.clock import now
from core.config import get_settings
from core.errors import Unauthorized

ALGORITHM = "HS256"


def create_token(user_id: str, token_version: int, kind: str) -> str:
    s = get_settings()
    ttl = timedelta(minutes=s.ACCESS_TOKEN_MINUTES) if kind == "access" else timedelta(days=s.REFRESH_TOKEN_DAYS)
    claims = {"sub": user_id, "ver": token_version, "typ": kind, "exp": now() + ttl, "jti": secrets.token_hex(8)}
    return jwt.encode(claims, s.SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str, kind: str) -> dict:
    try:
        claims = jwt.decode(token, get_settings().SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        raise Unauthorized("Invalid or expired token")
    if claims.get("typ") != kind or not claims.get("sub"):
        raise Unauthorized("Invalid token type")
    return claims


def generate_otp() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_otp(phone: str, code: str) -> str:
    return hmac.new(get_settings().SECRET_KEY.encode(), f"{phone}:{code}".encode(), hashlib.sha256).hexdigest()
