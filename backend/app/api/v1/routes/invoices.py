"""invoices.py"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
import uuid

from app.core.database import get_db
from app.core.security import require_permission
from app.models import Invoice, Customer, AuditLog
from app.schemas import InvoiceCreate, InvoiceOut, PaginatedResponse

router = APIRouter()


@router.get("", response_model=PaginatedResponse)
async def list_invoices(
    page: int = Query(1, ge=1), page_size: int = Query(50, le=500),
    period: str = Query(""), search: str = Query(""),
    current_user=Depends(require_permission("invoices:read")),
    db: AsyncSession = Depends(get_db),
):
    q = select(Invoice).where(Invoice.tenant_id == current_user._tenant_id)
    if period:
        q = q.where(Invoice.posting_period == period)
    if search:
        q = q.where(Invoice.invoice_number.ilike(f"%{search}%"))
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar()
    items = (await db.execute(q.order_by(Invoice.issue_date.desc()).offset((page-1)*page_size).limit(page_size))).scalars().all()
    return PaginatedResponse(
        items=[InvoiceOut.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
        pages=(total + page_size - 1) // page_size,
    )


@router.post("", response_model=InvoiceOut, status_code=201)
async def create_invoice(
    data: InvoiceCreate,
    current_user=Depends(require_permission("invoices:write")),
    db: AsyncSession = Depends(get_db),
):
    cust = (await db.execute(
        select(Customer).where(Customer.tenant_id == current_user._tenant_id, Customer.external_id == data.customer_external_id)
    )).scalar_one_or_none()
    if not cust:
        from fastapi import HTTPException
        raise HTTPException(400, f"Cliente '{data.customer_external_id}' no encontrado")

    inv_data = data.model_dump(exclude={"customer_external_id"})
    invoice = Invoice(
        id=uuid.uuid4(), tenant_id=current_user._tenant_id,
        customer_id=cust.id,
        posting_period=data.issue_date.strftime("%b %Y"),
        **inv_data,
    )
    db.add(invoice)
    await db.commit()
    await db.refresh(invoice)
    return InvoiceOut.model_validate(invoice)
