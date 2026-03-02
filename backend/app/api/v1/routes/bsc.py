"""bsc.py"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
import uuid
from app.core.database import get_db
from app.core.security import require_permission
from app.models import BscIndicator, BscMeasurement
from app.schemas import BscIndicatorCreate, BscIndicatorOut, BscMeasurementCreate, BscMeasurementOut

router = APIRouter()


@router.get("/indicators", response_model=list[BscIndicatorOut])
async def list_indicators(
    current_user=Depends(require_permission("bsc:read")), db: AsyncSession = Depends(get_db),
):
    q = select(BscIndicator).where(BscIndicator.tenant_id == current_user._tenant_id, BscIndicator.is_active == True)
    return [BscIndicatorOut.model_validate(i) for i in (await db.execute(q)).scalars().all()]


@router.post("/indicators", response_model=BscIndicatorOut, status_code=201)
async def create_indicator(
    data: BscIndicatorCreate,
    current_user=Depends(require_permission("bsc:write")), db: AsyncSession = Depends(get_db),
):
    ind = BscIndicator(id=uuid.uuid4(), tenant_id=current_user._tenant_id, **data.model_dump())
    db.add(ind)
    await db.commit()
    await db.refresh(ind)
    return BscIndicatorOut.model_validate(ind)


@router.get("/measurements", response_model=list[BscMeasurementOut])
async def list_measurements(
    indicator_id: uuid.UUID | None = None,
    current_user=Depends(require_permission("bsc:read")), db: AsyncSession = Depends(get_db),
):
    q = select(BscMeasurement).where(BscMeasurement.tenant_id == current_user._tenant_id)
    if indicator_id:
        q = q.where(BscMeasurement.indicator_id == indicator_id)
    return [BscMeasurementOut.model_validate(m) for m in (await db.execute(q.order_by(BscMeasurement.measurement_date.desc()))).scalars().all()]


@router.post("/measurements", response_model=BscMeasurementOut, status_code=201)
async def create_measurement(
    data: BscMeasurementCreate,
    current_user=Depends(require_permission("bsc:write")), db: AsyncSession = Depends(get_db),
):
    m = BscMeasurement(id=uuid.uuid4(), tenant_id=current_user._tenant_id, **data.model_dump())
    db.add(m)
    await db.commit()
    await db.refresh(m)
    return BscMeasurementOut.model_validate(m)
