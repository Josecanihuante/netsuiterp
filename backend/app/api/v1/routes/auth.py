from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import uuid

from app.core.database import get_db
from app.core.security import hash_password, verify_password, create_access_token, create_refresh_token, decode_token
from app.models import Tenant, User, AuditLog
from app.schemas import UserRegister, UserLogin, TokenResponse, UserOut

router = APIRouter()


@router.post("/register", response_model=TokenResponse, status_code=201)
async def register(data: UserRegister, request: Request, db: AsyncSession = Depends(get_db)):
    """Create a new tenant + owner user."""
    # Check slug availability
    existing = await db.execute(select(Tenant).where(Tenant.slug == data.tenant_slug))
    if existing.scalar_one_or_none():
        raise HTTPException(400, "Slug de empresa ya en uso")

    tenant = Tenant(
        id=uuid.uuid4(),
        name=data.tenant_name,
        slug=data.tenant_slug,
    )
    db.add(tenant)

    user = User(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        email=data.email,
        full_name=data.full_name,
        hashed_password=hash_password(data.password),
        role="owner",
    )
    db.add(user)

    log = AuditLog(
        id=uuid.uuid4(), tenant_id=tenant.id, user_id=user.id,
        action="REGISTER", resource_type="user", resource_id=str(user.id),
        ip_address=request.client.host if request.client else None,
    )
    db.add(log)
    await db.commit()

    access = create_access_token(str(user.id), str(tenant.id), user.role)
    refresh = create_refresh_token(str(user.id), str(tenant.id))
    return TokenResponse(access_token=access, refresh_token=refresh, user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenResponse)
async def login(data: UserLogin, request: Request, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.email == data.email))
    user = result.scalar_one_or_none()
    if not user or not verify_password(data.password, user.hashed_password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Credenciales incorrectas")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Usuario inactivo")

    from sqlalchemy import update
    from datetime import datetime, timezone
    await db.execute(
        update(User).where(User.id == user.id).values(last_login=datetime.now(timezone.utc))
    )

    log = AuditLog(
        id=uuid.uuid4(), tenant_id=user.tenant_id, user_id=user.id,
        action="LOGIN", resource_type="user", resource_id=str(user.id),
        ip_address=request.client.host if request.client else None,
    )
    db.add(log)
    await db.commit()

    access = create_access_token(str(user.id), str(user.tenant_id), user.role)
    refresh = create_refresh_token(str(user.id), str(user.tenant_id))
    return TokenResponse(access_token=access, refresh_token=refresh, user=UserOut.model_validate(user))


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(refresh_token: str, db: AsyncSession = Depends(get_db)):
    payload = decode_token(refresh_token)
    if payload.get("type") != "refresh":
        raise HTTPException(401, "Refresh token requerido")

    user = await db.get(User, uuid.UUID(payload["sub"]))
    if not user or not user.is_active:
        raise HTTPException(401, "Usuario no encontrado")

    access = create_access_token(str(user.id), str(user.tenant_id), user.role)
    new_refresh = create_refresh_token(str(user.id), str(user.tenant_id))
    return TokenResponse(access_token=access, refresh_token=new_refresh, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
async def get_me(current_user=Depends(__import__("app.core.security", fromlist=["get_current_user"]).get_current_user)):
    return UserOut.model_validate(current_user)
