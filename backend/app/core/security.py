import base64
from datetime import datetime, timedelta, timezone
import hashlib
from typing import Optional, Union, Any
import jwt
import bcrypt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.database import get_db

oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.API_V1_STR}/auth/login", auto_error=False)

BCRYPT_SHA256_PREFIX = "bcrypt_sha256$"
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 256


def _prehash_password_for_bcrypt(password: str) -> bytes:
    """
    Deterministic SHA-256 -> Base64 pre-hash (always 44 ASCII bytes).
    Prevents bcrypt's 72-byte limit from ever truncating or crashing on
    long ASCII or multi-byte Unicode (e.g., Tamil) passwords.
    """
    digest = hashlib.sha256(password.encode("utf-8")).digest()
    return base64.b64encode(digest)


def validate_password_input(password: str) -> str:
    if not isinstance(password, str) or not password.strip():
        raise ValueError("Password cannot be empty.")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters long.")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise ValueError(f"Password cannot exceed {MAX_PASSWORD_LENGTH} characters.")
    return password


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verify plain_password against hashed_password.
    - New hashes (`bcrypt_sha256$...`): SHA-256 pre-hashed bcrypt (full Unicode, zero truncation).
    - Legacy hashes (`$2b$`/`$2a$`): Direct UTF-8 bcrypt check for backwards compatibility with
      existing local accounts (safely returns False if >72 UTF-8 bytes without raising ValueError).
    """
    if not isinstance(plain_password, str) or not isinstance(hashed_password, str) or not hashed_password:
        return False
    try:
        if hashed_password.startswith(BCRYPT_SHA256_PREFIX):
            raw_bcrypt_hash = hashed_password[len(BCRYPT_SHA256_PREFIX):].encode("utf-8")
            return bcrypt.checkpw(_prehash_password_for_bcrypt(plain_password), raw_bcrypt_hash)
        # Legacy compatibility path for pre-existing $2b$ hashes
        pw_bytes = plain_password.encode("utf-8")
        if len(pw_bytes) > 72:
            return False
        return bcrypt.checkpw(pw_bytes, hashed_password.encode("utf-8"))
    except Exception:
        return False


def get_password_hash(password: str) -> str:
    """Hash password using Unicode-safe, zero-truncation bcrypt_sha256$ scheme."""
    if not isinstance(password, str) or not password:
        raise ValueError("Password cannot be empty.")
    hashed = bcrypt.hashpw(_prehash_password_for_bcrypt(password), bcrypt.gensalt()).decode("utf-8")
    return f"{BCRYPT_SHA256_PREFIX}{hashed}"


def create_access_token(subject: Union[str, Any], expires_delta: Optional[timedelta] = None) -> str:
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)

    to_encode = {"exp": expire, "sub": str(subject)}
    encoded_jwt = jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    return encoded_jwt


def get_current_user(token: Optional[str] = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    from app.models.models import User
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Could not validate credentials",
            )
    except jwt.PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
        )
    if user_id.isdigit():
        user = db.query(User).filter(User.id == int(user_id)).first()
    else:
        user = db.query(User).filter(User.email == user_id).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user
