# ── accounts.py ────────────────────────────────────────────────────────────────
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
import uuid

from app.core.database import get_db
from app.core.security import get_current_user, require_permission
from app.models import Account, AuditLog
from app.schemas import AccountCreate, AccountOut, AccountUpdate, PaginatedResponse

router = APIRouter()


@router.get("", response_model=PaginatedResponse)
async def list_accounts(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    search: str = Query(""),
    current_user=Depends(require_permission("accounts:read")),
    db: AsyncSession = Depends(get_db),
):
    tenant_id = current_user._tenant_id
    q = select(Account).where(Account.tenant_id == tenant_id, Account.is_active == True)
    if search:
        q = q.where(Account.name.ilike(f"%{search}%") | Account.number.ilike(f"%{search}%"))

    total_res = await db.execute(select(func.count()).select_from(q.subquery()))
    total = total_res.scalar()

    q = q.order_by(Account.number).offset((page-1)*page_size).limit(page_size)
    result = await db.execute(q)
    items = result.scalars().all()

    return PaginatedResponse(
        items=[AccountOut.model_validate(a) for a in items],
        total=total, page=page, page_size=page_size,
        pages=(total + page_size - 1) // page_size,
    )


@router.post("", response_model=AccountOut, status_code=201)
async def create_account(
    data: AccountCreate,
    current_user=Depends(require_permission("accounts:write")),
    db: AsyncSession = Depends(get_db),
):
    # Check duplicate number in tenant
    existing = await db.execute(
        select(Account).where(Account.tenant_id == current_user._tenant_id, Account.number == data.number)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(409, f"Cuenta {data.number} ya existe")

    account = Account(id=uuid.uuid4(), tenant_id=current_user._tenant_id, **data.model_dump())
    db.add(account)

    db.add(AuditLog(
        id=uuid.uuid4(), tenant_id=current_user._tenant_id, user_id=current_user.id,
        action="CREATE", resource_type="account", resource_id=str(account.id),
        after_data=data.model_dump(mode="json"),
    ))
    await db.commit()
    await db.refresh(account)
    return AccountOut.model_validate(account)


@router.patch("/{account_id}", response_model=AccountOut)
async def update_account(
    account_id: uuid.UUID, data: AccountUpdate,
    current_user=Depends(require_permission("accounts:write")),
    db: AsyncSession = Depends(get_db),
):
    account = await db.get(Account, account_id)
    if not account or account.tenant_id != current_user._tenant_id:
        raise HTTPException(404, "Cuenta no encontrada")

    before = AccountOut.model_validate(account).model_dump(mode="json")
    for k, v in data.model_dump(exclude_none=True).items():
        setattr(account, k, v)

    db.add(AuditLog(
        id=uuid.uuid4(), tenant_id=current_user._tenant_id, user_id=current_user.id,
        action="UPDATE", resource_type="account", resource_id=str(account_id),
        before_data=before, after_data=data.model_dump(exclude_none=True, mode="json"),
    ))
    await db.commit()
    await db.refresh(account)
    return AccountOut.model_validate(account)


@router.delete("/{account_id}", status_code=204)
async def deactivate_account(
    account_id: uuid.UUID,
    current_user=Depends(require_permission("accounts:write")),
    db: AsyncSession = Depends(get_db),
):
    account = await db.get(Account, account_id)
    if not account or account.tenant_id != current_user._tenant_id:
        raise HTTPException(404, "Cuenta no encontrada")
    account.is_active = False
    await db.commit()
