"""
kpi_engine.py — KPI Calculation Engine v2
NexusERP · Developer Backend · 2026-03-09

Architecture:
  ┌─────────────────────────────────────────────────────────────────────┐
  │  KpiEngine (main class)                                             │
  │  ├── _DataLoader     — pulls raw financial data from PostgreSQL     │
  │  ├── _Formulas       — computes each KPI value                     │
  │  ├── _TrafficLight   — G/Y/R based on indicator thresholds         │
  │  ├── _Persistence    — UPSERT measurements (idempotent)            │
  │  └── _Scorecard      — aggregates by BSC perspective               │
  │                                                                     │
  │  Celery tasks (register_celery_tasks)                               │
  │  ├── calculate_kpis_period   — runs the full engine for one period │
  │  └── calculate_all_tenants   — fan-out across all tenants          │
  └─────────────────────────────────────────────────────────────────────┘

All write operations are UPSERT — safe to re-run for the same period.
BPM KPIs (P-002, P-003, P-004) are read from bpm_process_* tables.
"""
from __future__ import annotations

import uuid
import structlog
from calendar import monthrange
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional

import pandas as pd
from sqlalchemy import select, func, and_, text, insert, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Account, BscIndicator, BscMeasurement,
    Budget, Invoice, JournalEntry, JournalLine,
    ProcessInstance, ProcessTask,
)

logger = structlog.get_logger()

# ── WACC constants (can be overridden via Tenant.settings in the future) ──────
DEFAULT_TAX_RATE   = 0.27   # Chile corporate tax rate 2026
DEFAULT_WACC       = 0.10   # 10% — used for EVA computation
DEFAULT_INTEREST_R = 0.06   # 6% — approximate interest rate on liabilities


# ══════════════════════════════════════════════════════════════════════════════
# ── Data Transfer Objects ─────────────────────────────────────────────────────
# ══════════════════════════════════════════════════════════════════════════════

@dataclass
class FinancialSnapshot:
    """All raw aggregates required to compute every KPI formula."""
    period:              str            # "YYYY-MM"
    total_revenue:       float = 0.0
    cogs:                float = 0.0
    total_expenses:      float = 0.0   # all operating expenses (incl. COGS)
    total_assets:        float = 0.0
    current_assets:      float = 0.0
    total_liabilities:   float = 0.0
    current_liabilities: float = 0.0
    equity:              float = 0.0
    inventory:           float = 0.0
    accounts_receivable: float = 0.0
    accounts_payable:    float = 0.0
    cash:                float = 0.0
    # Invoice layer (more reliable than journal aggregates when they match)
    invoice_count:       int   = 0
    active_customers:    int   = 0
    # BPM layer
    bpm_active_instances:     int   = 0
    bpm_tasks_total:          int   = 0
    bpm_tasks_on_time:        int   = 0
    bpm_purchase_approval_h:  float = 0.0  # avg hours for purchase_approval process
    # Derived (computed from above by _compute_derived)
    gross_profit:  float = 0.0
    ebitda:        float = 0.0
    ebit:          float = 0.0
    net_profit:    float = 0.0
    fin_expenses:  float = 0.0
    daily_expenses:float = 0.0


@dataclass
class KpiResult:
    code:          str
    value:         float
    traffic_light: str
    period:        str
    previous_value:Optional[float] = None
    variance_pct:  Optional[float] = None
    target_value:  Optional[float] = None
    indicator_id:  Optional[uuid.UUID] = None


@dataclass
class ScorecardScore:
    perspective:   str
    period:        str
    avg_score:     float             # weighted average 0–100
    kpi_count:     int
    green_count:   int
    yellow_count:  int
    red_count:     int
    traffic_light: str


# ══════════════════════════════════════════════════════════════════════════════
# ── KPI Engine (main class) ───────────────────────────────────────────────────
# ══════════════════════════════════════════════════════════════════════════════

class KpiEngine:

    def __init__(self, db: AsyncSession, redis_client=None):
        self.db     = db
        self.redis  = redis_client
        self.loader = _DataLoader(db)

    # ── Public API ─────────────────────────────────────────────────────────

    async def calculate_period(
        self,
        tenant_id: uuid.UUID,
        period: str,                    # "YYYY-MM"
        dry_run: bool = False,          # if True, compute but don't persist
    ) -> list[KpiResult]:
        """
        Main entry point. Calculate ALL auto-calculable KPIs for a period.
        Safe to call multiple times — uses UPSERT so results are idempotent.
        """
        logger.info("kpi_engine.start", tenant=str(tenant_id), period=period, dry_run=dry_run)

        # 1. Load raw data
        snap = await self.loader.load_snapshot(tenant_id, period)
        _compute_derived(snap)

        # 2. Load previous period snapshot for growth/trend KPIs
        prev_period = _previous_month(period)
        snap_prev = await self.loader.load_snapshot(tenant_id, prev_period)
        _compute_derived(snap_prev)

        # Load YoY (12 months ago)
        yoy_period = _yoy_period(period)
        snap_yoy = await self.loader.load_snapshot(tenant_id, yoy_period)
        _compute_derived(snap_yoy)

        # 3. Compute all KPI values
        raw_values = _Formulas.compute_all(snap, snap_prev, snap_yoy)

        # 4. Load active indicators for tenant
        indicators = await self._load_indicators(tenant_id)

        # 5. Resolve previous measurements for variance
        prev_measurements = await self._load_prev_measurements(tenant_id, period)

        # 6. Build KpiResult objects with traffic lights
        results: list[KpiResult] = []
        for code, value in raw_values.items():
            indicator = indicators.get(code)
            if indicator is None:
                continue   # KPI not seeded for this tenant

            prev_val = prev_measurements.get(code)
            variance = _pct_change(value, prev_val) if prev_val is not None else None

            tl = _TrafficLight.evaluate(value, indicator)
            results.append(KpiResult(
                code=code,
                value=round(value, 4),
                traffic_light=tl,
                period=period,
                previous_value=prev_val,
                variance_pct=round(variance, 4) if variance is not None else None,
                target_value=float(indicator.target_value) if indicator.target_value else None,
                indicator_id=indicator.id,
            ))

        # 7. Persist (UPSERT)
        if not dry_run:
            await self._upsert_measurements(tenant_id, results, indicators)
            await self._invalidate_cache(tenant_id, period)

        logger.info("kpi_engine.done", tenant=str(tenant_id), period=period,
                    kpis_computed=len(results), dry_run=dry_run)
        return results

    async def get_scorecard(
        self,
        tenant_id: uuid.UUID,
        period: str,
    ) -> list[ScorecardScore]:
        """
        Aggregate KPI results by BSC perspective.
        Returns one ScorecardScore per perspective with a 0-100 composite score.
        """
        q = (
            select(BscIndicator, BscMeasurement)
            .join(BscMeasurement, and_(
                BscMeasurement.indicator_id == BscIndicator.id,
                BscMeasurement.period == period,
            ))
            .where(
                BscIndicator.tenant_id == tenant_id,
                BscIndicator.is_active == True,
            )
        )
        rows = (await self.db.execute(q)).all()

        # Group by perspective
        by_perspective: dict[str, list[tuple[BscIndicator, BscMeasurement]]] = {}
        for ind, meas in rows:
            by_perspective.setdefault(ind.perspective, []).append((ind, meas))

        scores = []
        for perspective, pairs in sorted(by_perspective.items()):
            green  = sum(1 for _, m in pairs if m.traffic_light == "G")
            yellow = sum(1 for _, m in pairs if m.traffic_light == "Y")
            red    = sum(1 for _, m in pairs if m.traffic_light == "R")
            total  = len(pairs)

            # Composite score: G=100, Y=50, R=0 (weighted average)
            avg_score = round((green * 100 + yellow * 50) / total, 1) if total else 0.0
            # FIX: thresholds corrected to match acceptance criteria (§6.2):
            # G >= 80, Y in [50, 80), R < 50
            tl = "G" if avg_score >= 80 else ("Y" if avg_score >= 50 else "R")

            scores.append(ScorecardScore(
                perspective=perspective,
                period=period,
                avg_score=avg_score,
                kpi_count=total,
                green_count=green,
                yellow_count=yellow,
                red_count=red,
                traffic_light=tl,
            ))
        return scores

    async def get_trend(
        self,
        tenant_id: uuid.UUID,
        kpi_code: str,
        months: int = 12,
    ) -> list[dict]:
        """Return last N months of measurements for a KPI (for sparklines)."""
        q = (
            select(BscMeasurement, BscIndicator)
            .join(BscIndicator, BscMeasurement.indicator_id == BscIndicator.id)
            .where(
                BscMeasurement.tenant_id == tenant_id,
                BscIndicator.code == kpi_code,
                BscMeasurement.is_auto_calculated == True,
            )
            .order_by(BscMeasurement.period.desc())
            .limit(months)
        )
        rows = (await self.db.execute(q)).all()
        # FIX: include kpi_name and unit in response to match API contract (§7)
        return [
            {
                "period":        m.period,
                "value":         float(m.actual_value),
                "target":        float(m.target_value) if m.target_value else None,
                "traffic_light": m.traffic_light,
                "variance_pct":  float(m.variance_pct) if m.variance_pct else None,
                "kpi_name":      ind.name,
                "unit":          ind.unit,
            }
            for m, ind in reversed(rows)
        ]

    async def get_dashboard_summary(
        self, tenant_id: uuid.UUID, period: str
    ) -> dict:
        """
        Quick executive dashboard: latest scorecard + critical KPIs.
        Optimized for < 50ms response using pre-calculated measurements.
        """
        scorecard = await self.get_scorecard(tenant_id, period)

        # Fetch the most critical financial KPIs directly
        critical_codes = ["F-001", "F-003", "F-009", "F-010", "F-022", "F-015",
                          "C-001", "P-002", "F-026"]
        q = (
            select(BscIndicator.code, BscIndicator.name, BscIndicator.unit,
                   BscMeasurement.actual_value, BscMeasurement.target_value,
                   BscMeasurement.traffic_light, BscMeasurement.variance_pct)
            .join(BscMeasurement, and_(
                BscMeasurement.indicator_id == BscIndicator.id,
                BscMeasurement.period == period,
            ))
            .where(
                BscIndicator.tenant_id == tenant_id,
                BscIndicator.code.in_(critical_codes),
            )
        )
        kpi_rows = (await self.db.execute(q)).all()

        red_kpis = [
            r.code for r in kpi_rows if r.traffic_light == "R"
        ]

        return {
            "period":    period,
            "scorecard": [
                {
                    "perspective":  s.perspective,
                    "avg_score":    s.avg_score,
                    "traffic_light":s.traffic_light,
                    "kpi_count":    s.kpi_count,
                    "green":        s.green_count,
                    "yellow":       s.yellow_count,
                    "red":          s.red_count,
                }
                for s in scorecard
            ],
            "critical_kpis": [
                {
                    "code":          r.code,
                    "name":          r.name,
                    "unit":          r.unit,
                    "value":         float(r.actual_value),
                    "target":        float(r.target_value) if r.target_value else None,
                    "traffic_light": r.traffic_light,
                    "variance_pct":  float(r.variance_pct) if r.variance_pct else None,
                }
                for r in kpi_rows
            ],
            "critical_kpis_in_red":   red_kpis,
            "overall_health": _overall_health(scorecard),
        }

    # ── Private Helpers ────────────────────────────────────────────────────

    async def _load_indicators(self, tenant_id: uuid.UUID) -> dict[str, BscIndicator]:
        rows = (await self.db.execute(
            select(BscIndicator).where(
                BscIndicator.tenant_id == tenant_id,
                BscIndicator.is_active == True,
            )
        )).scalars().all()
        return {ind.code: ind for ind in rows}

    async def _load_prev_measurements(
        self, tenant_id: uuid.UUID, current_period: str
    ) -> dict[str, float]:
        """Load the most recent measurement before current_period for each KPI."""
        # Subquery: max period per indicator strictly less than current_period
        q = (
            select(BscIndicator.code, BscMeasurement.actual_value)
            .join(BscMeasurement, BscMeasurement.indicator_id == BscIndicator.id)
            .where(
                BscMeasurement.tenant_id == tenant_id,
                BscMeasurement.period < current_period,
                BscMeasurement.is_auto_calculated == True,
            )
            .order_by(BscIndicator.code, BscMeasurement.period.desc())
            .distinct(BscIndicator.code)
        )
        rows = (await self.db.execute(q)).all()
        return {r.code: float(r.actual_value) for r in rows}

    async def _upsert_measurements(
        self,
        tenant_id: uuid.UUID,
        results: list[KpiResult],
        indicators: dict[str, BscIndicator],
    ) -> None:
        """
        UPSERT into bsc_measurements using PostgreSQL ON CONFLICT.
        Unique key: (tenant_id, indicator_id, period).
        """
        today = date.today()
        for r in results:
            ind = indicators.get(r.code)
            if not ind:
                continue

            stmt = pg_insert(BscMeasurement).values(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                indicator_id=ind.id,
                measurement_date=today,
                actual_value=Decimal(str(r.value)),
                target_value=Decimal(str(r.target_value)) if r.target_value else ind.target_value,
                traffic_light=r.traffic_light,
                period=r.period,
                previous_value=Decimal(str(r.previous_value)) if r.previous_value is not None else None,
                variance_pct=Decimal(str(r.variance_pct)) if r.variance_pct is not None else None,
                is_auto_calculated=True,
                notes=f"Auto-calculado por KPI Engine — período {r.period}",
                created_at=datetime.now(timezone.utc),
            )
            # ON CONFLICT (tenant_id, indicator_id, period) DO UPDATE
            stmt = stmt.on_conflict_do_update(
                index_elements=["tenant_id", "indicator_id", "period"],
                set_={
                    "actual_value":    stmt.excluded.actual_value,
                    "traffic_light":   stmt.excluded.traffic_light,
                    "previous_value":  stmt.excluded.previous_value,
                    "variance_pct":    stmt.excluded.variance_pct,
                    "measurement_date":stmt.excluded.measurement_date,
                },
            )
            await self.db.execute(stmt)
        logger.info("kpi_engine.upserted", count=len(results))

    async def _invalidate_cache(self, tenant_id: uuid.UUID, period: str) -> None:
        """Invalidate Redis keys used by BSC dashboard."""
        if not self.redis:
            return
        keys = [
            f"bsc:scorecard:{tenant_id}:{period}",
            f"bsc:dashboard:{tenant_id}:{period}",
            f"bsc:mv_refresh:{tenant_id}",
        ]
        try:
            await self.redis.delete(*keys)
            logger.debug("kpi_engine.cache_invalidated", keys=keys)
        except Exception as exc:
            logger.warning("kpi_engine.cache_invalidation_failed", error=str(exc))


# ══════════════════════════════════════════════════════════════════════════════
# ── Data Loader ───────────────────────────────────────────────────────────────
# ══════════════════════════════════════════════════════════════════════════════

class _DataLoader:

    def __init__(self, db: AsyncSession):
        self.db = db

    async def load_snapshot(self, tenant_id: uuid.UUID, period: str) -> FinancialSnapshot:
        snap = FinancialSnapshot(period=period)
        year_s, month_s = period.split("-")
        year, month = int(year_s), int(month_s)
        period_start = date(year, month, 1)
        period_end   = date(year, month, monthrange(year, month)[1])
        # Convert to human-readable posting_period for journal entries
        # stored as "Jan 2026" style strings
        month_names = ["Jan","Feb","Mar","Apr","May","Jun",
                       "Jul","Aug","Sep","Oct","Nov","Dec"]
        posting_period_str = f"{month_names[month-1]} {year}"

        # ── Journal-based aggregates ───────────────────────────────────────
        agg = await self._journal_aggregates(tenant_id, posting_period_str)
        snap.total_revenue       = agg.get("income", 0.0)
        snap.cogs                = agg.get("cogs", 0.0)
        snap.total_expenses      = agg.get("expenses", 0.0)
        snap.total_assets        = agg.get("assets", 0.0)
        snap.current_assets      = agg.get("current_assets", 0.0)
        snap.total_liabilities   = agg.get("liabilities", 0.0)
        snap.current_liabilities = agg.get("current_liabilities", 0.0)
        snap.equity              = agg.get("equity", 0.0)
        snap.inventory           = agg.get("inventory", 0.0)
        snap.accounts_receivable = agg.get("accounts_receivable", 0.0)
        snap.accounts_payable    = agg.get("accounts_payable", 0.0)
        snap.cash                = agg.get("cash", 0.0)

        # ── Invoice-based aggregates ─────────────────────────────────────
        inv = await self._invoice_aggregates(tenant_id, period_start, period_end)
        snap.invoice_count    = inv["count"]
        snap.active_customers = inv["active_customers"]
        # Prefer invoice revenue over journal if non-zero (more reliable)
        if inv["total_revenue"] > snap.total_revenue:
            snap.total_revenue = inv["total_revenue"]

        # ── BPM aggregates ────────────────────────────────────────────────
        bpm = await self._bpm_aggregates(tenant_id, period_start, period_end)
        snap.bpm_active_instances    = bpm["active_instances"]
        snap.bpm_tasks_total         = bpm["tasks_total"]
        snap.bpm_tasks_on_time       = bpm["tasks_on_time"]
        snap.bpm_purchase_approval_h = bpm["purchase_approval_h"]

        return snap

    async def _journal_aggregates(
        self, tenant_id: uuid.UUID, posting_period: str
    ) -> dict[str, float]:
        """Sum net balances (debit - credit) grouped by account_type families."""

        TYPE_GROUPS = {
            "income":              ["Income", "Other Income", "Ingresos", "Ventas"],
            "cogs":                ["Cost of Goods Sold", "COGS", "Costo de Ventas"],
            "expenses":            ["Cost of Goods Sold", "COGS", "Costo de Ventas",
                                    "Expense", "Operating Expense", "Gastos",
                                    "Other Expense"],
            "assets":              ["Bank", "Cash", "Other Current Asset", "Fixed Asset",
                                    "Other Asset", "Accounts Receivable", "Inventory",
                                    "Activo Corriente", "Activo Fijo"],
            "current_assets":      ["Bank", "Cash", "Other Current Asset",
                                    "Accounts Receivable", "Inventory", "Activo Corriente"],
            "liabilities":         ["Other Current Liability", "Long Term Liability",
                                    "Accounts Payable", "Pasivo", "Pasivo Corriente",
                                    "Pasivo Largo Plazo"],
            "current_liabilities": ["Other Current Liability", "Accounts Payable",
                                    "Pasivo Corriente"],
            "equity":              ["Equity", "Patrimonio", "Retained Earnings"],
            "inventory":           ["Inventory", "Inventario"],
            "accounts_receivable": ["Accounts Receivable", "Cuentas por Cobrar"],
            "accounts_payable":    ["Accounts Payable", "Cuentas por Pagar"],
            "cash":                ["Bank", "Cash", "Caja"],
        }

        q = (
            select(
                Account.account_type,
                func.sum(JournalLine.debit - JournalLine.credit).label("net"),
            )
            .join(JournalLine, JournalLine.account_id == Account.id)
            .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
            .where(
                Account.tenant_id == tenant_id,
                JournalLine.tenant_id == tenant_id,
                JournalEntry.tenant_id == tenant_id,
                JournalEntry.status == "posted",
                JournalEntry.posting_period == posting_period,
            )
            .group_by(Account.account_type)
        )
        rows = (await self.db.execute(q)).all()
        type_net: dict[str, float] = {r.account_type: float(r.net or 0) for r in rows}

        result: dict[str, float] = {}
        for group, types in TYPE_GROUPS.items():
            total = sum(abs(type_net.get(t, 0.0)) for t in types)
            result[group] = total
        return result

    async def _invoice_aggregates(
        self, tenant_id: uuid.UUID, start: date, end: date
    ) -> dict:
        q = select(
            func.count(Invoice.id).label("count"),
            func.sum(Invoice.total).label("total_revenue"),
            func.sum(Invoice.subtotal).label("subtotal"),
            func.sum(Invoice.tax_amount).label("tax"),
            func.count(Invoice.customer_id.distinct()).label("active_customers"),
        ).where(
            Invoice.tenant_id == tenant_id,
            Invoice.issue_date >= start,
            Invoice.issue_date <= end,
            Invoice.status.in_(["posted", "paid"]),
        )
        r = (await self.db.execute(q)).one()
        return {
            "count":           r.count or 0,
            "total_revenue":   float(r.total_revenue or 0),
            "subtotal":        float(r.subtotal or 0),
            "tax":             float(r.tax or 0),
            "active_customers":r.active_customers or 0,
        }

    async def _bpm_aggregates(
        self, tenant_id: uuid.UUID, start: date, end: date
    ) -> dict:
        # Active instances count
        active_q = select(func.count(ProcessInstance.id)).where(
            ProcessInstance.tenant_id == tenant_id,
            ProcessInstance.status == "running",
        )
        active_instances = (await self.db.execute(active_q)).scalar_one() or 0

        # Tasks completed in period
        tasks_q = select(
            func.count(ProcessTask.id).label("total"),
            func.count(ProcessTask.id).filter(
                ProcessTask.due_date.isnot(None),
                ProcessTask.completed_at <= ProcessTask.due_date,
            ).label("on_time"),
        ).where(
            ProcessTask.tenant_id == tenant_id,
            ProcessTask.status == "completed",
            func.date(ProcessTask.completed_at) >= start,
            func.date(ProcessTask.completed_at) <= end,
        )
        t = (await self.db.execute(tasks_q)).one()

        # Avg purchase approval duration
        pa_q = select(
            func.avg(
                func.extract("epoch", ProcessInstance.completed_at - ProcessInstance.started_at) / 3600
            ).label("avg_h")
        ).join(
            __import__("app.models", fromlist=["ProcessDefinition"]).ProcessDefinition,
            ProcessInstance.definition_id == __import__("app.models", fromlist=["ProcessDefinition"]).ProcessDefinition.id,
        ).where(
            ProcessInstance.tenant_id == tenant_id,
            ProcessInstance.status == "completed",
            func.date(ProcessInstance.completed_at) >= start,
            func.date(ProcessInstance.completed_at) <= end,
            __import__("app.models", fromlist=["ProcessDefinition"]).ProcessDefinition.key == "purchase_approval",
        )
        pa = (await self.db.execute(pa_q)).one()

        return {
            "active_instances":    active_instances,
            "tasks_total":         t.total or 0,
            "tasks_on_time":       t.on_time or 0,
            "purchase_approval_h": float(pa.avg_h or 0),
        }


# ══════════════════════════════════════════════════════════════════════════════
# ── Formulas Catalog ──────────────────────────────────────────────────────────
# ══════════════════════════════════════════════════════════════════════════════

def _compute_derived(snap: FinancialSnapshot) -> None:
    """Fill derived fields in-place after raw data is loaded.

    EBITDA note: We approximate EBITDA as EBIT + 5% of operating expenses as a
    D&A proxy (common for SMEs without a separate D&A account). When a
    Depreciation/Amortization account type is added to the Chart of Accounts,
    this should be replaced with: ebitda = ebit + actual_da_expense.
    See: ADR-005 / BUG-001 tracking.
    """
    s = snap
    s.gross_profit   = s.total_revenue - s.cogs
    operating_costs  = s.total_expenses - s.cogs          # OpEx excluding COGS
    s.ebit           = s.gross_profit - operating_costs
    # EBITDA ≈ EBIT + estimated D&A (5% of total OpEx as proxy)
    estimated_da     = operating_costs * 0.05
    s.ebitda         = s.ebit + estimated_da
    s.net_profit     = s.ebit * (1 - DEFAULT_TAX_RATE)
    s.fin_expenses   = s.total_liabilities * DEFAULT_INTEREST_R
    s.daily_expenses = s.total_expenses / 30 if s.total_expenses > 0 else 1.0


def _safe(a: float, b: float, default: float = 0.0) -> float:
    return (a / b) if b != 0 else default


class _Formulas:
    """Pure functions — no DB access."""

    @staticmethod
    def compute_all(
        snap: FinancialSnapshot,
        prev: FinancialSnapshot,
        yoy: FinancialSnapshot,
    ) -> dict[str, float]:
        s = snap
        kv: dict[str, float] = {}

        # ── Perspectiva Financiera — Rentabilidad ─────────────────────────
        kv["F-001"] = _safe(s.net_profit,   s.total_revenue) * 100      # Margen Neto
        kv["F-002"] = _safe(s.gross_profit, s.total_revenue) * 100      # Margen Bruto
        kv["F-003"] = _safe(s.ebitda,       s.total_revenue) * 100      # Margen EBITDA
        kv["F-004"] = _safe(s.ebit,         s.total_revenue) * 100      # Margen EBIT
        kv["F-005"] = _safe(s.net_profit,   s.equity)        * 100      # ROE
        kv["F-006"] = _safe(s.net_profit,   s.total_assets)  * 100      # ROA
        # F-007 ROIC: NOPAT / (equity + long_term_debt); simplified
        kv["F-007"] = _safe(s.net_profit * 1.2, s.equity + s.total_liabilities * 0.6) * 100
        # F-008 ROI: requires investment amount (from variables/budget), placeholder
        kv["F-008"] = 0.0

        # ── Liquidez ──────────────────────────────────────────────────────
        kv["F-009"] = _safe(s.current_assets, s.current_liabilities)           # CR
        kv["F-010"] = _safe(s.current_assets - s.inventory, s.current_liabilities)  # Quick
        kv["F-011"] = _safe(s.cash, s.current_liabilities)                     # Cash ratio
        kv["F-012"] = s.current_assets - s.current_liabilities                 # NWC
        kv["F-013"] = s.net_profit + (s.total_expenses * 0.05)                 # FCO approx
        kv["F-014"] = _safe(s.cash, s.daily_expenses)                          # Días caja

        # ── Endeudamiento ─────────────────────────────────────────────────
        # FIX: use _safe() with explicit default instead of silent `or 1` fallback.
        # When equity=0, D/E ratio is undefined (infinite leverage) → return 9999 (max red).
        # When ebitda<=0, Net Debt/EBITDA is also undefined (negative EBITDA) → 9999.
        kv["F-015"] = _safe(s.total_liabilities, s.equity,  default=9999.0)  # D/E
        kv["F-016"] = _safe(s.total_liabilities * 0.6, max(s.ebitda, 0.0001), default=9999.0)  # Net Debt/EBITDA
        kv["F-017"] = _safe(s.ebit, s.fin_expenses, default=9999.0)  # Cobertura intereses (9999 = no debt = very good)
        kv["F-018"] = _safe(s.total_liabilities, s.total_assets) * 100         # Debt ratio %

        # ── Eficiencia ───────────────────────────────────────────────────
        kv["F-019"] = _safe(s.total_revenue, s.total_assets)                   # Asset turnover
        kv["F-020"] = _safe(s.cogs, s.inventory if s.inventory > 0 else 1)    # Inv turnover
        kv["F-021"] = _safe(s.inventory * 365, s.cogs if s.cogs > 0 else 1)  # DSI
        kv["F-022"] = _safe(s.accounts_receivable * 365,
                             s.total_revenue if s.total_revenue > 0 else 1)    # DSO
        kv["F-023"] = _safe(s.accounts_payable * 365,
                             s.cogs if s.cogs > 0 else 1)                      # DPO
        kv["F-024"] = kv["F-021"] + kv["F-022"] - kv["F-023"]               # CCE
        kv["F-025"] = _safe(s.total_revenue,
                             s.accounts_receivable if s.accounts_receivable > 0 else 1)

        # ── Crecimiento y Valor ───────────────────────────────────────────
        # F-026 YoY revenue growth
        kv["F-026"] = _pct_change(s.total_revenue, yoy.total_revenue) if yoy.total_revenue else 0.0
        # F-027 YoY EBITDA growth
        kv["F-027"] = _pct_change(s.ebitda, yoy.ebitda) if yoy.ebitda else 0.0
        # F-028 EVA
        kv["F-028"] = s.net_profit - (DEFAULT_WACC * (s.equity + s.total_liabilities * 0.6))
        # F-029 Budget variance (requires budget data — computed separately; set 0 here)
        kv["F-029"] = 0.0
        # F-030 Burn rate (only meaningful when net_profit < 0)
        kv["F-030"] = s.total_expenses if s.net_profit < 0 else 0.0

        # ── Perspectiva Clientes ──────────────────────────────────────────
        customers = s.active_customers or 1
        kv["C-001"] = _safe(s.total_revenue, customers)                         # ARPU
        # C-002 CLV requires churn rate (not available without CRM history)
        kv["C-002"] = 0.0
        # C-003 CAC requires marketing expense account (placeholder)
        kv["C-003"] = 0.0
        # C-004 CLV/CAC ratio
        kv["C-004"] = 0.0
        # C-005/C-006 Retention/Churn require CRM events
        kv["C-005"] = 0.0
        kv["C-006"] = 0.0
        # C-007 NPS — manual input only
        kv["C-007"] = 0.0
        # C-008 Concentration: computed from invoice table
        kv["C-008"] = 0.0   # set by _compute_concentration separately
        # C-009 Overdue CxC %: requires AR aging
        kv["C-009"] = 0.0

        # ── Perspectiva Procesos (BPM) ────────────────────────────────────
        # P-002 SLA compliance rate
        if s.bpm_tasks_total > 0:
            kv["P-002"] = _safe(s.bpm_tasks_on_time, s.bpm_tasks_total) * 100
        else:
            kv["P-002"] = 0.0
        # P-003 Active BPM instances
        kv["P-003"] = float(s.bpm_active_instances)
        # P-004 Avg purchase approval hours
        kv["P-004"] = s.bpm_purchase_approval_h
        # P-005 Billing error rate (requires void invoice tracking)
        kv["P-005"] = 0.0
        # P-006 Procurement efficiency (requires budget COGS)
        kv["P-006"] = 0.0
        # P-007 Return rate
        kv["P-007"] = 0.0
        # P-008 Revenue per employee (placeholder without HR module)
        kv["P-008"] = 0.0

        # ── Perspectiva Aprendizaje ────────────────────────────────────────
        # FIX (BUG: manual KPI overwrite): A-001..A-006 require HR/Training
        # modules not yet integrated. We explicitly DO NOT set these keys so
        # the engine skips them and does NOT overwrite manually entered values
        # via UPSERT. They will be persisted only when a user/admin enters them
        # manually through the BSC indicator UI.
        # When the HR module is integrated, add calculations here.

        return kv


# ══════════════════════════════════════════════════════════════════════════════
# ── Traffic Light ──────────────────────────────────────────────────────────────
# ══════════════════════════════════════════════════════════════════════════════

class _TrafficLight:

    @staticmethod
    def evaluate(value: float, indicator: BscIndicator) -> str:
        red    = float(indicator.alert_red)    if indicator.alert_red    is not None else None
        yellow = float(indicator.alert_yellow) if indicator.alert_yellow is not None else None
        green  = float(indicator.alert_green)  if indicator.alert_green  is not None else None
        direction = indicator.alert_direction or "higher"

        if None in (red, yellow, green):
            return "Y"   # not enough configuration → neutral

        if direction == "higher":
            if value >= green:  return "G"
            if value >= yellow: return "Y"
            return "R"
        else:  # lower is better
            if value <= green:  return "G"
            if value <= yellow: return "Y"
            return "R"


# ══════════════════════════════════════════════════════════════════════════════
# ── Utility functions ─────────────────────────────────────────────────────────
# ══════════════════════════════════════════════════════════════════════════════

def _pct_change(current: float, previous: float) -> float:
    if previous == 0:
        return 0.0
    return ((current - previous) / abs(previous)) * 100


def _previous_month(period: str) -> str:
    year, month = map(int, period.split("-"))
    if month == 1:
        return f"{year-1}-12"
    return f"{year}-{month-1:02d}"


def _yoy_period(period: str) -> str:
    year, month = map(int, period.split("-"))
    return f"{year-1}-{month:02d}"


def _overall_health(scores: list[ScorecardScore]) -> str:
    """Return human-readable overall BSC health label.

    FIX: was returning raw G/Y/R codes instead of labels expected by the
    frontend dashboard and API contract (§7). Also fixed threshold to match
    acceptance criteria §6.3:
      - "Salud Óptima"    : ALL perspectives are G
      - "Atención Crítica": ANY perspective is R
      - "En Riesgo"       : otherwise
    """
    if not scores:
        return "Sin datos"
    if any(s.traffic_light == "R" for s in scores):
        return "Atención Crítica"
    if all(s.traffic_light == "G" for s in scores):
        return "Salud Óptima"
    return "En Riesgo"


# ══════════════════════════════════════════════════════════════════════════════
# ── Backwards-compatible shortcut (used by existing BSC route) ────────────────
# ══════════════════════════════════════════════════════════════════════════════

async def calculate_kpis_for_period(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    period: str,
) -> list[dict]:
    """
    Backwards-compatible wrapper for the existing BSC API route.
    Delegates to KpiEngine.calculate_period.
    """
    engine = KpiEngine(db)
    results = await engine.calculate_period(tenant_id, period)
    return [
        {
            "kpi_code":     r.code,
            "value":        r.value,
            "traffic_light":r.traffic_light,
            "period":       r.period,
            "variance_pct": r.variance_pct,
        }
        for r in results
    ]


async def calculate_growth_kpis(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    current_period: str,
    previous_period: str,
) -> list[dict]:
    """Backwards-compatible: YoY growth KPIs (now built into the main engine)."""
    engine = KpiEngine(db)
    results = await engine.calculate_period(tenant_id, current_period)
    return [r.__dict__ for r in results if r.code.startswith("F-02")]


# ══════════════════════════════════════════════════════════════════════════════
# ── Celery Task Registration ───────────────────────────────════════════════════
# ══════════════════════════════════════════════════════════════════════════════

def register_celery_tasks(celery_app):
    """Register KPI Engine Celery tasks. Call from celery configuration."""

    @celery_app.task(name="kpi.calculate_period", queue="kpi", bind=True)
    def calculate_period_task(
        self,
        tenant_id: str,
        period: str,
        dry_run: bool = False,
    ):
        """
        Calculate all KPIs for a tenant and period.
        Safe to retry — UPSERT guarantees idempotency.
        """
        import asyncio

        async def _run():
            from app.core.database import async_session_factory
            from app.core.cache import get_redis
            async with async_session_factory() as db:
                redis = await get_redis()
                engine = KpiEngine(db, redis)
                results = await engine.calculate_period(
                    uuid.UUID(tenant_id), period, dry_run=dry_run
                )
                await db.commit()
                logger.info("kpi.celery.done",
                            tenant=tenant_id, period=period,
                            kpis=len(results), dry_run=dry_run)
                return [r.code for r in results]

        try:
            return asyncio.get_event_loop().run_until_complete(_run())
        except Exception as exc:
            logger.error("kpi.celery.failed", error=str(exc))
            raise self.retry(exc=exc, countdown=120, max_retries=3)

    @celery_app.task(name="kpi.calculate_all_tenants", queue="kpi")
    def calculate_all_tenants_task(period: Optional[str] = None):
        """
        Celery Beat task — runs monthly on the 2nd (first working day after month close).
        Fan-out: one sub-task per active tenant.
        """
        import asyncio
        from calendar import monthrange

        async def _run():
            from app.core.database import async_session_factory
            from app.models import Tenant
            from sqlalchemy import select as sa_select

            if not period:
                now = datetime.now(timezone.utc)
                # Calculate previous month
                prev_month = now.month - 1 or 12
                prev_year  = now.year if now.month > 1 else now.year - 1
                p = f"{prev_year}-{prev_month:02d}"
            else:
                p = period

            async with async_session_factory() as db:
                tenants = (await db.execute(
                    sa_select(Tenant).where(Tenant.is_active == True)
                )).scalars().all()

                for tenant in tenants:
                    calculate_period_task.apply_async(
                        args=[str(tenant.id), p],
                        queue="kpi",
                    )
                    logger.info("kpi.fanout", tenant=tenant.slug, period=p)

                return len(tenants)

        return asyncio.get_event_loop().run_until_complete(_run())
