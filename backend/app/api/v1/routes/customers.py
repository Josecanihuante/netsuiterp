from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
import uuid

from app.core.database import get_db
from app.core.security import require_permission
from app.models import Customer, AuditLog
from app.schemas import CustomerCreate, CustomerOut, CustomerUpdate, PaginatedResponse

router = APIRouter()


@router.get("", response_model=PaginatedResponse)
async def list_customers(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, le=500),
    search: str = Query(""),
    current_user=Depends(require_permission("customers:read")),
    db: AsyncSession = Depends(get_db),
):
    q = select(Customer).where(Customer.tenant_id == current_user._tenant_id, Customer.is_active == True)
    if search:
        q = q.where(Customer.company_name.ilike(f"%{search}%") | Customer.tax_id.ilike(f"%{search}%") | Customer.external_id.ilike(f"%{search}%"))
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar()
    items = (await db.execute(q.order_by(Customer.company_name).offset((page-1)*page_size).limit(page_size))).scalars().all()
    return PaginatedResponse(
        items=[CustomerOut.model_validate(c) for c in items],
        total=total, page=page, page_size=page_size,
        pages=(total + page_size - 1) // page_size,
    )


@router.post("", response_model=CustomerOut, status_code=201)
async def create_customer(
    data: CustomerCreate,
    current_user=Depends(require_permission("customers:write")),
    db: AsyncSession = Depends(get_db),
):
    customer = Customer(id=uuid.uuid4(), tenant_id=current_user._tenant_id, **data.model_dump())
    db.add(customer)
    db.add(AuditLog(
        id=uuid.uuid4(), tenant_id=current_user._tenant_id, user_id=current_user.id,
        action="CREATE", resource_type="customer", resource_id=str(customer.id),
        after_data=data.model_dump(mode="json"),
    ))
    await db.commit()
    await db.refresh(customer)
    return CustomerOut.model_validate(customer)


@router.patch("/{customer_id}", response_model=CustomerOut)
async def update_customer(
    customer_id: uuid.UUID, data: CustomerUpdate,
    current_user=Depends(require_permission("customers:write")),
    db: AsyncSession = Depends(get_db),
):
    customer = await db.get(Customer, customer_id)
    if not customer or customer.tenant_id != current_user._tenant_id:
        raise HTTPException(404, "Cliente no encontrado")
    for k, v in data.model_dump(exclude_none=True).items():
        setattr(customer, k, v)
    await db.commit()
    await db.refresh(customer)
    return CustomerOut.model_validate(customer)
