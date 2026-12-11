import hashlib
import hmac
import secrets
import time
import uuid

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlmodel import Session

from app.database import get_session
from app.models import AuthToken, User

_PASSWORD_SCRYPT_N = 2**14
_PASSWORD_SCRYPT_R = 8
_PASSWORD_SCRYPT_P = 1
_TOKEN_LIFETIME_SECONDS = 30 * 24 * 60 * 60
_bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    derived_key = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_PASSWORD_SCRYPT_N,
        r=_PASSWORD_SCRYPT_R,
        p=_PASSWORD_SCRYPT_P,
        dklen=64,
    )
    return (
        f"scrypt${_PASSWORD_SCRYPT_N}${_PASSWORD_SCRYPT_R}"
        f"${_PASSWORD_SCRYPT_P}${salt.hex()}${derived_key.hex()}"
    )


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algorithm, n, r, p, salt_hex, key_hex = stored_hash.split("$")
        if algorithm != "scrypt":
            return False
        expected_key = bytes.fromhex(key_hex)
        actual_key = hashlib.scrypt(
            password.encode("utf-8"),
            salt=bytes.fromhex(salt_hex),
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=len(expected_key),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual_key, expected_key)


def _token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def issue_token(session: Session, user: User) -> str:
    token = secrets.token_urlsafe(32)
    session.add(
        AuthToken(
            token_hash=_token_digest(token),
            user_id=user.id,
            expires_at=int(time.time()) + _TOKEN_LIFETIME_SECONDS,
        )
    )
    session.commit()
    return token


def revoke_token(session: Session, token: str) -> None:
    stored_token = session.get(AuthToken, _token_digest(token))
    if stored_token is not None:
        session.delete(stored_token)
        session.commit()


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    session: Session = Depends(get_session),
) -> User:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Please sign in to continue.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None or credentials.scheme.casefold() != "bearer":
        raise unauthorized

    token_hash = _token_digest(credentials.credentials)
    stored_token = session.get(AuthToken, token_hash)
    if stored_token is None:
        raise unauthorized
    if stored_token.expires_at <= int(time.time()):
        session.delete(stored_token)
        session.commit()
        raise unauthorized
    user = session.get(User, stored_token.user_id)
    if user is None:
        session.delete(stored_token)
        session.commit()
        raise unauthorized
    return user


def new_user_id() -> str:
    return str(uuid.uuid4())
