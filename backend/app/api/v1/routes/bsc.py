"""bsc.py — Extended BSC + KPI Engine Routes"""
from __future__ import annotations

from datetime import date
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
import uuid

from app.core.database import get_db
from app.core.security import require_permission
from app.models import BscIndicator, BscMeasurement
from app.schemas import (
    BscIndicatorCreate, BscIndicatorOut,
    BscMeasurementCreate, BscMeasurementOut,
)

router = APIRouter()


# ── Extended output schemas ────────────────────────────────────────────────────
class BscIndicatorExtOut(BaseModel):
    model_config = {"from_attributes": True}
    id: uuid.UUID
    code: str
    name: str
    perspective: str
    unit: Optional[str]
    target_value: Optional[float]
    objective: Optional[str]
    formula: Optional[str]
    frequency: str
    category: Optional[str]
    alert_red: Optional[float]
    alert_yellow: Optional[float]
    alert_green: Optional[float]
    alert_direction: str
    is_active: bool


class BscMeasurementExtOut(BaseModel):
    model_config = {"from_attributes": True}
    id: uuid.UUID
    indicator_id: uuid.UUID
    measurement_date: date
    actual_value: float
    target_value: Optional[float]
    traffic_light: Optional[str]
    period: Optional[str]
    previous_value: Optional[float]
    variance_pct: Optional[float]
    is_auto_calculated: bool
    notes: Optional[str]


class KpiCalculationResult(BaseModel):
    kpi_code: str
    value: float
    traffic_light: str
    period: str


class ScorecardPerspective(BaseModel):
    perspective: str
    color: str
    kpis: list[dict]
    overall_traffic_light: str


class ScorecardOut(BaseModel):
    period: str
    perspectives: list[ScorecardPerspective]
    calculated_at: str


# ── Indicators CRUD ────────────────────────────────────────────────────────────
@router.get("/indicators", response_model=list[BscIndicatorExtOut])
async def list_indicators(
    perspective: Optional[str] = None,
    category: Optional[str] = None,
    current_user=Depends(require_permission("bsc:read")),
    db: AsyncSession = Depends(get_db),
):
    """List KPI indicators. Optionally filter by BSC perspective or category."""
    q = select(BscIndicator).where(
        BscIndicator.tenant_id == current_user._tenant_id,
        BscIndicator.is_active == True,
    )
    if perspective:
        q = q.where(BscIndicator.perspective == perspective)
    if category:
        q = q.where(BscIndicator.category == category)
    q = q.order_by(BscIndicator.code)
    rows = (await db.execute(q)).scalars().all()
    return [BscIndicatorExtOut.model_validate(i) for i in rows]


@router.post("/indicators", response_model=BscIndicatorExtOut, status_code=201)
async def create_indicator(
    data: BscIndicatorCreate,
    current_user=Depends(require_permission("bsc:write")),
    db: AsyncSession = Depends(get_db),
):
    ind = BscIndicator(id=uuid.uuid4(), tenant_id=current_user._tenant_id, **data.model_dump())
    db.add(ind)
    await db.commit()
    await db.refresh(ind)
    return BscIndicatorExtOut.model_validate(ind)


@router.put("/indicators/{indicator_id}", response_model=BscIndicatorExtOut)
async def update_indicator(
    indicator_id: uuid.UUID,
    data: BscIndicatorCreate,
    current_user=Depends(require_permission("bsc:write")),
    db: AsyncSession = Depends(get_db),
):
    ind = await _get_indicator(db, indicator_id, current_user._tenant_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(ind, field, value)
    await db.commit()
    await db.refresh(ind)
    return BscIndicatorExtOut.model_validate(ind)


# ── Measurements CRUD ──────────────────────────────────────────────────────────
@router.get("/measurements", response_model=list[BscMeasurementExtOut])
async def list_measurements(
    indicator_id: Optional[uuid.UUID] = None,
    period: Optional[str] = None,
    current_user=Depends(require_permission("bsc:read")),
    db: AsyncSession = Depends(get_db),
):
    q = select(BscMeasurement).where(BscMeasurement.tenant_id == current_user._tenant_id)
    if indicator_id:
        q = q.where(BscMeasurement.indicator_id == indicator_id)
    if period:
        q = q.where(BscMeasurement.period == period)
    q = q.order_by(BscMeasurement.measurement_date.desc())
    rows = (await db.execute(q)).scalars().all()
    return [BscMeasurementExtOut.model_validate(m) for m in rows]


@router.post("/measurements", response_model=BscMeasurementExtOut, status_code=201)
async def create_measurement(
    data: BscMeasurementCreate,
    current_user=Depends(require_permission("bsc:write")),
    db: AsyncSession = Depends(get_db),
):
    m = BscMeasurement(id=uuid.uuid4(), tenant_id=current_user._tenant_id, **data.model_dump())
    db.add(m)
    await db.commit()
    await db.refresh(m)
    return BscMeasurementExtOut.model_validate(m)


@router.get("/measurements/{indicator_id}/history", response_model=list[BscMeasurementExtOut])
async def measurement_history(
    indicator_id: uuid.UUID,
    limit: int = Query(default=12, le=36),
    current_user=Depends(require_permission("bsc:read")),
    db: AsyncSession = Depends(get_db),
):
    """Return historical measurements for a KPI (for trend charts)."""
    q = (
        select(BscMeasurement)
        .where(
            BscMeasurement.tenant_id == current_user._tenant_id,
            BscMeasurement.indicator_id == indicator_id,
        )
        .order_by(BscMeasurement.measurement_date.desc())
        .limit(limit)
    )
    rows = (await db.execute(q)).scalars().all()
    return [BscMeasurementExtOut.model_validate(m) for m in reversed(rows)]


# ── KPI Engine — Auto Calculate ────────────────────────────────────────────────
@router.post("/calculate/{period}", response_model=list[KpiCalculationResult])
async def calculate_kpis(
    period: str,  # e.g. "2026-03"
    current_user=Depends(require_permission("bsc:write")),
    db: AsyncSession = Depends(get_db),
):
    """
    Trigger automatic calculation of all financial KPIs for a given period.
    Period format: YYYY-MM (e.g. 2026-03)
    """
    import re
    if not re.match(r"^\d{4}-\d{2}$", period):
        raise HTTPException(status_code=422, detail="Período debe tener formato YYYY-MM (ej: 2026-03)")

    from app.services.kpi_engine import calculate_kpis_for_period
    results = await calculate_kpis_for_period(db, current_user._tenant_id, period)
    return [KpiCalculationResult(**r) for r in results]


# ── Scorecard Summary (todas las perspectivas) ─────────────────────────────────
@router.get("/scorecard/{period}", response_model=ScorecardOut)
async def get_scorecard(
    period: str,
    current_user=Depends(require_permission("bsc:read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Return a full Balanced Scorecard for the given period,
    grouped by the 4 BSC perspectives with traffic-light summary.
    """
    from datetime import datetime

    PERSPECTIVE_COLORS = {
        "Financiera": "#3B82F6",
        "Clientes": "#10B981",
        "Procesos": "#F59E0B",
        "Aprendizaje": "#8B5CF6",
    }

    # Fetch all indicators with their latest measurement for this period
    q_indicators = select(BscIndicator).where(
        BscIndicator.tenant_id == current_user._tenant_id,
        BscIndicator.is_active == True,
    ).order_by(BscIndicator.code)
    indicators = (await db.execute(q_indicators)).scalars().all()

    # Fetch measurements for the period
    q_measurements = select(BscMeasurement).where(
        BscMeasurement.tenant_id == current_user._tenant_id,
        BscMeasurement.period == period,
    )
    measurements_by_indicator: dict[uuid.UUID, BscMeasurement] = {}
    for m in (await db.execute(q_measurements)).scalars().all():
        # Keep the most recent measurement per indicator
        existing = measurements_by_indicator.get(m.indicator_id)
        if existing is None or m.measurement_date > existing.measurement_date:
            measurements_by_indicator[m.indicator_id] = m

    # Group by perspective
    perspectives_data: dict[str, list[dict]] = {
        "Financiera": [], "Clientes": [], "Procesos": [], "Aprendizaje": []
    }
    for ind in indicators:
        m = measurements_by_indicator.get(ind.id)
        kpi_dict: dict[str, Any] = {
            "code": ind.code,
            "name": ind.name,
            "unit": ind.unit,
            "formula": ind.formula,
            "frequency": ind.frequency,
            "category": ind.category,
            "target_value": float(ind.target_value) if ind.target_value else None,
            "actual_value": float(m.actual_value) if m else None,
            "previous_value": float(m.previous_value) if m and m.previous_value else None,
            "variance_pct": float(m.variance_pct) if m and m.variance_pct else None,
            "traffic_light": m.traffic_light if m else "N/A",
            "is_auto_calculated": m.is_auto_calculated if m else False,
        }
        perspective = ind.perspective
        if perspective in perspectives_data:
            perspectives_data[perspective].append(kpi_dict)

    def _overall_light(kpis: list[dict]) -> str:
        lights = [k["traffic_light"] for k in kpis if k["traffic_light"] not in (None, "N/A")]
        if not lights:
            return "N/A"
        if "R" in lights:
            return "R"
        if "Y" in lights:
            return "Y"
        return "G"

    perspectives_out = [
        ScorecardPerspective(
            perspective=name,
            color=PERSPECTIVE_COLORS.get(name, "#6B7280"),
            kpis=kpis,
            overall_traffic_light=_overall_light(kpis),
        )
        for name, kpis in perspectives_data.items()
        if kpis
    ]

    return ScorecardOut(
        period=period,
        perspectives=perspectives_out,
        calculated_at=datetime.utcnow().isoformat(),
    )


# ── Seed KPIs for tenant ───────────────────────────────────────────────────────
@router.post("/seed", status_code=201)
async def seed_kpis_endpoint(
    current_user=Depends(require_permission("bsc:write")),
    db: AsyncSession = Depends(get_db),
):
    """
    Seed all 53 KPI definitions from the catalog for the current tenant.
    Safe to run multiple times (upsert behaviour).
    """
    from app.services.kpi_seed import seed_kpis
    await seed_kpis(current_user._tenant_id, db)
    return {"message": "KPIs sembrados correctamente", "count": 53}


# ── KPI Engine v2 — Engine Scorecard ──────────────────────────────────────────
@router.get("/engine/scorecard/{period}",
            summary="Scorecard BSC agregado por perspectiva (KpiEngine v2)")
async def engine_scorecard(
    period: str,
    current_user=Depends(require_permission("bsc:read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Retorna un scorecard compuesto por las 4 perspectivas BSC.
    Calcula un score 0–100 ponderado (G=100, Y=50, R=0) y semáforo global.
    Más ligero que /scorecard/{period}: solo agrega, no devuelve lista KPI.
    """
    from app.services.kpi_engine import KpiEngine
    engine = KpiEngine(db)
    scores = await engine.get_scorecard(current_user._tenant_id, period)
    return {
        "period": period,
        "perspectives": [
            {
                "perspective":   s.perspective,
                "avg_score":     s.avg_score,
                "traffic_light": s.traffic_light,
                "kpi_count":     s.kpi_count,
                "green":         s.green_count,
                "yellow":        s.yellow_count,
                "red":           s.red_count,
            }
            for s in scores
        ],
        "overall_health": "G" if all(s.traffic_light == "G" for s in scores)
                         else ("R" if any(s.traffic_light == "R" for s in scores) else "Y"),
    }


# ── KPI Engine v2 — Trend (Sparkline) ─────────────────────────────────────────
@router.get("/engine/trend/{kpi_code}",
            summary="Histórico de 12 meses de un KPI (para sparklines)")
async def engine_trend(
    kpi_code: str,
    months: int = Query(12, ge=3, le=36),
    current_user=Depends(require_permission("bsc:read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Retorna los últimos N meses de mediciones auto-calculadas para un KPI.
    Ideal para sparklines y gráficos de tendencia en el dashboard.
    """
    from app.services.kpi_engine import KpiEngine
    engine = KpiEngine(db)
    trend = await engine.get_trend(current_user._tenant_id, kpi_code, months)
    if not trend:
        raise HTTPException(
            status_code=404,
            detail=f"No se encontraron mediciones auto-calculadas para KPI '{kpi_code}'",
        )
    return {
        "kpi_code": kpi_code,
        "months_returned": len(trend),
        "data": trend,
    }


# ── KPI Engine v2 — Executive Dashboard Summary ────────────────────────────────
@router.get("/engine/dashboard/{period}",
            summary="Dashboard ejecutivo: scorecard + KPIs críticos + semáforo global")
async def engine_dashboard(
    period: str,
    current_user=Depends(require_permission("bsc:read")),
    db: AsyncSession = Depends(get_db),
):
    """
    KPIs rápidos para el panel ejecutivo principal.
    Retorna: scorecard por perspectiva, 9 KPIs críticos y semáforo global.
    Optimizado para tiempos de respuesta < 50ms.
    """
    from app.services.kpi_engine import KpiEngine
    engine = KpiEngine(db)
    return await engine.get_dashboard_summary(current_user._tenant_id, period)


# ── KPI Engine v2 — Dry Run Calculate ─────────────────────────────────────────
@router.post("/engine/calculate/{period}",
             summary="Calcular KPIs con UPSERT idempotente (KpiEngine v2)")
async def engine_calculate(
    period: str,
    dry_run: bool = Query(False, description="Si true, calcula sin persistir"),
    current_user=Depends(require_permission("bsc:write")),
    db: AsyncSession = Depends(get_db),
):
    """
    Calcula todos los KPIs auto-calculables usando el KpiEngine v2.
    - UPSERT idempotente — seguro de repetir para el mismo período
    - dry_run=true: calcula y retorna valores sin guardar en BD
    - Invalida cache Redis al persistir
    """
    import re
    if not re.match(r"^\d{4}-\d{2}$", period):
        raise HTTPException(status_code=422, detail="Período debe ser YYYY-MM (ej: 2026-03)")

    from app.services.kpi_engine import KpiEngine
    engine = KpiEngine(db)
    results = await engine.calculate_period(current_user._tenant_id, period, dry_run=dry_run)
    if not dry_run:
        await db.commit()

    return {
        "period":    period,
        "dry_run":   dry_run,
        "calculated":len(results),
        "results": [
            {
                "code":          r.code,
                "value":         r.value,
                "traffic_light": r.traffic_light,
                "variance_pct":  r.variance_pct,
                "previous_value":r.previous_value,
            }
            for r in results
        ],
        "summary": {
            "green":  sum(1 for r in results if r.traffic_light == "G"),
            "yellow": sum(1 for r in results if r.traffic_light == "Y"),
            "red":    sum(1 for r in results if r.traffic_light == "R"),
        },
    }


# ── Perspectives summary ───────────────────────────────────────────────────────
@router.get("/perspectives")
async def list_perspectives(
    current_user=Depends(require_permission("bsc:read")),
    db: AsyncSession = Depends(get_db),
):
    """Return KPI counts grouped by perspective and category."""
    q = select(
        BscIndicator.perspective,
        BscIndicator.category,
        func.count(BscIndicator.id).label("count"),
    ).where(
        BscIndicator.tenant_id == current_user._tenant_id,
        BscIndicator.is_active == True,
    ).group_by(BscIndicator.perspective, BscIndicator.category)
    rows = (await db.execute(q)).all()
    result: dict[str, Any] = {}
    for row in rows:
        if row.perspective not in result:
            result[row.perspective] = {"total": 0, "categories": {}}
        result[row.perspective]["total"] += row.count
        result[row.perspective]["categories"][row.category or "General"] = row.count
    return result


# ── Private helpers ────────────────────────────────────────────────────────────
async def _get_indicator(
    db: AsyncSession, indicator_id: uuid.UUID, tenant_id: uuid.UUID
) -> BscIndicator:
    row = (await db.execute(
        select(BscIndicator).where(
            BscIndicator.id == indicator_id,
            BscIndicator.tenant_id == tenant_id,
        )
    )).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Indicador KPI no encontrado")
    return row

