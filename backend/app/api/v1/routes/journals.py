"""journals.py"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
import uuid

from app.core.database import get_db
from app.core.security import require_permission
from app.models import JournalEntry, JournalLine, Account, AuditLog
from app.schemas import JournalEntryCreate, JournalEntryOut, PaginatedResponse

router = APIRouter()


@router.get("", response_model=PaginatedResponse)
async def list_journals(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, le=500),
    period: str = Query(""),
    search: str = Query(""),
    current_user=Depends(require_permission("journals:read")),
    db: AsyncSession = Depends(get_db),
):
    tenant_id = current_user._tenant_id
    q = select(JournalEntry).where(JournalEntry.tenant_id == tenant_id)
    if period:
        q = q.where(JournalEntry.posting_period == period)
    if search:
        q = q.where(JournalEntry.memo.ilike(f"%{search}%") | JournalEntry.external_id.ilike(f"%{search}%"))

    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar()
    items_q = q.options(selectinload(JournalEntry.lines)).order_by(JournalEntry.entry_date.desc()).offset((page-1)*page_size).limit(page_size)
    items = (await db.execute(items_q)).scalars().all()

    return PaginatedResponse(
        items=[JournalEntryOut.model_validate(j) for j in items],
        total=total, page=page, page_size=page_size,
        pages=(total + page_size - 1) // page_size,
    )


@router.post("", response_model=JournalEntryOut, status_code=201)
async def create_journal(
    data: JournalEntryCreate,
    current_user=Depends(require_permission("journals:write")),
    db: AsyncSession = Depends(get_db),
):
    tenant_id = current_user._tenant_id
    # Resolve account numbers to IDs
    account_numbers = [l.account_number for l in data.lines]
    acc_result = await db.execute(
        select(Account).where(Account.tenant_id == tenant_id, Account.number.in_(account_numbers))
    )
    acc_map = {a.number: a.id for a in acc_result.scalars().all()}

    entry = JournalEntry(
        id=uuid.uuid4(), tenant_id=tenant_id,
        external_id=data.external_id,
        entry_date=data.entry_date,
        posting_period=data.entry_date.strftime("%b %Y"),
        memo=data.memo, source_module=data.source_module,
        created_by=current_user.id,
    )
    db.add(entry)

    for line_data in data.lines:
        acct_id = acc_map.get(line_data.account_number)
        if not acct_id:
            raise HTTPException(400, f"Cuenta '{line_data.account_number}' no encontrada")
        line = JournalLine(
            id=uuid.uuid4(), tenant_id=tenant_id,
            entry_id=entry.id, account_id=acct_id,
            debit=line_data.debit, credit=line_data.credit, memo=line_data.memo,
        )
        db.add(line)

    db.add(AuditLog(
        id=uuid.uuid4(), tenant_id=tenant_id, user_id=current_user.id,
        action="CREATE", resource_type="journal_entry", resource_id=str(entry.id),
        after_data={"memo": data.memo, "lines": len(data.lines)},
    ))
    await db.commit()
    await db.refresh(entry)
    return JournalEntryOut.model_validate(entry)
