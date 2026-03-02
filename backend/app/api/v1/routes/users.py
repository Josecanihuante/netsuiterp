from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import uuid
from app.core.database import get_db
from app.core.security import require_permission, hash_password
from app.models import User
from app.schemas import UserCreate, UserOut

router = APIRouter()


@router.get("", response_model=list[UserOut])
async def list_users(
    current_user=Depends(require_permission("users:read")),
    db: AsyncSession = Depends(get_db),
):
    q = select(User).where(User.tenant_id == current_user._tenant_id)
    return [UserOut.model_validate(u) for u in (await db.execute(q)).scalars().all()]


@router.post("", response_model=UserOut, status_code=201)
async def invite_user(
    data: UserCreate,
    current_user=Depends(require_permission("users:write")),
    db: AsyncSession = Depends(get_db),
):
    existing = (await db.execute(select(User).where(User.tenant_id == current_user._tenant_id, User.email == data.email))).scalar_one_or_none()
    if existing:
        raise HTTPException(409, "Email ya registrado en este tenant")
    user = User(
        id=uuid.uuid4(), tenant_id=current_user._tenant_id,
        email=data.email, full_name=data.full_name,
        hashed_password=hash_password(data.password), role=data.role,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return UserOut.model_validate(user)


@router.patch("/{user_id}/role")
async def update_role(
    user_id: uuid.UUID, role: str,
    current_user=Depends(require_permission("users:write")),
    db: AsyncSession = Depends(get_db),
):
    valid_roles = {"owner","admin","accountant","analyst","viewer"}
    if role not in valid_roles:
        raise HTTPException(400, f"Rol inválido. Válidos: {valid_roles}")
    user = await db.get(User, user_id)
    if not user or user.tenant_id != current_user._tenant_id:
        raise HTTPException(404, "Usuario no encontrado")
    user.role = role
    await db.commit()
    return {"ok": True, "role": role}
