from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import uuid
from app.core.database import get_db
from app.core.security import require_permission
from app.models import Budget
from app.schemas import BudgetCreate, BudgetOut

router = APIRouter()


@router.get("", response_model=list[BudgetOut])
async def list_budget(
    year: int = Query(2025),
    current_user=Depends(require_permission("budget:read")),
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import extract
    q = select(Budget).where(
        Budget.tenant_id == current_user._tenant_id,
        extract("year", Budget.period_start) == year,
    ).order_by(Budget.period_start)
    return [BudgetOut.model_validate(b) for b in (await db.execute(q)).scalars().all()]


@router.post("", response_model=BudgetOut, status_code=201)
async def create_budget(
    data: BudgetCreate,
    current_user=Depends(require_permission("budget:write")),
    db: AsyncSession = Depends(get_db),
):
    b = Budget(id=uuid.uuid4(), tenant_id=current_user._tenant_id, **data.model_dump())
    db.add(b)
    await db.commit()
    await db.refresh(b)
    return BudgetOut.model_validate(b)
