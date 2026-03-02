from datetime import datetime, timedelta, timezone
from typing import Optional, List
import uuid

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text

from app.core.config import settings
from app.core.database import get_db

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
bearer_scheme = HTTPBearer()

# ── RBAC permissions ──────────────────────────────────────────────────────────
ROLE_PERMISSIONS = {
    "owner": ["*"],  # All permissions
    "admin": [
        "accounts:read", "accounts:write",
        "journals:read", "journals:write",
        "customers:read", "customers:write",
        "invoices:read", "invoices:write",
        "bsc:read", "bsc:write",
        "budget:read", "budget:write",
        "import:run",
        "users:read", "users:write",
        "audit:read",
    ],
    "accountant": [
        "accounts:read", "accounts:write",
        "journals:read", "journals:write",
        "invoices:read", "invoices:write",
        "budget:read", "budget:write",
        "import:run",
        "audit:read",
    ],
    "analyst": [
        "accounts:read",
        "journals:read",
        "customers:read",
        "invoices:read",
        "bsc:read", "bsc:write",
        "budget:read",
    ],
    "viewer": [
        "accounts:read",
        "journals:read",
        "customers:read",
        "invoices:read",
        "bsc:read",
        "budget:read",
    ],
}


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(
    subject: str, tenant_id: str, role: str, extra: dict = {}
) -> str:
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )
    payload = {
        "sub": subject,
        "tenant_id": tenant_id,
        "role": role,
        "exp": expire,
        "iat": datetime.now(timezone.utc),
        "type": "access",
        **extra,
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_refresh_token(subject: str, tenant_id: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(
        days=settings.REFRESH_TOKEN_EXPIRE_DAYS
    )
    payload = {
        "sub": subject,
        "tenant_id": tenant_id,
        "exp": expire,
        "type": "refresh",
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido o expirado",
            headers={"WWW-Authenticate": "Bearer"},
        )


# ── FastAPI dependencies ──────────────────────────────────────────────────────
async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
):
    payload = decode_token(credentials.credentials)
    if payload.get("type") != "access":
        raise HTTPException(status_code=401, detail="Token de acceso requerido")

    from app.models.user import User
    user = await db.get(User, uuid.UUID(payload["sub"]))
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Usuario no encontrado o inactivo")

    # Set RLS context
    await db.execute(text("SET LOCAL app.tenant_id = :tid"), {"tid": payload["tenant_id"]})
    user._tenant_id = uuid.UUID(payload["tenant_id"])
    user._role = payload["role"]
    return user


def require_permission(permission: str):
    """Dependency factory for permission-based access control."""
    async def _check(current_user=Depends(get_current_user)):
        role = getattr(current_user, "_role", "viewer")
        perms = ROLE_PERMISSIONS.get(role, [])
        if "*" not in perms and permission not in perms:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permiso requerido: {permission}",
            )
        return current_user
    return _check
