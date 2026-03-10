"""
finance_service.py — Finance Domain Service
NexusERP · Developer Backend · 2026-03-09

Business logic for:
- Chart of Accounts (CRUD + hierarchy)
- Journal Entries (post, void, draft → posted invariant)
- Invoices (issue, pay, void)
- Budget vs Actual analysis
- Financial statements (Trial Balance, P&L, Balance Sheet)
- Audit log on every mutation
"""
from __future__ import annotations

import uuid
import structlog
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import select, func, and_, case, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import (
    Account, JournalEntry, JournalLine,
    Invoice, Budget, AuditLog, Customer,
)

logger = structlog.get_logger()


# ── Account Service ────────────────────────────────────────────────────────────

async def get_account_by_number(
    db: AsyncSession, tenant_id: uuid.UUID, number: str
) -> Account:
    row = (await db.execute(
        select(Account).where(
            Account.tenant_id == tenant_id,
            Account.number == number,
            Account.is_active == True,
        )
    )).scalar_one_or_none()
    if not row:
        raise HTTPException(
            status_code=404,
            detail=f"Cuenta '{number}' no encontrada o inactiva",
        )
    return row


async def get_account_or_404(
    db: AsyncSession, tenant_id: uuid.UUID, account_id: uuid.UUID
) -> Account:
    row = (await db.execute(
        select(Account).where(
            Account.id == account_id,
            Account.tenant_id == tenant_id,
        )
    )).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Cuenta no encontrada")
    return row


async def list_accounts(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    account_type: Optional[str] = None,
    include_inactive: bool = False,
    parent_id: Optional[uuid.UUID] = None,
) -> list[Account]:
    q = select(Account).where(Account.tenant_id == tenant_id)
    if not include_inactive:
        q = q.where(Account.is_active == True)
    if account_type:
        q = q.where(Account.account_type == account_type)
    if parent_id is not None:
        q = q.where(Account.parent_id == parent_id)
    q = q.order_by(Account.number)
    return list((await db.execute(q)).scalars().all())


async def create_account(
    db: AsyncSession, tenant_id: uuid.UUID, user_id: uuid.UUID, data: dict
) -> Account:
    # Validate number uniqueness
    existing = (await db.execute(
        select(Account).where(
            Account.tenant_id == tenant_id,
            Account.number == data["number"],
        )
    )).scalar_one_or_none()
    if existing:
        raise HTTPException(
            status_code=409,
            detail=f"Ya existe una cuenta con el número '{data['number']}'",
        )
    account = Account(id=uuid.uuid4(), tenant_id=tenant_id, **data)
    db.add(account)
    await db.flush()
    await _audit(db, tenant_id, user_id, "CREATE", "account", str(account.id), None, data)
    logger.info("account.created", tenant_id=str(tenant_id), number=data["number"])
    return account


async def update_account(
    db: AsyncSession, tenant_id: uuid.UUID, user_id: uuid.UUID,
    account_id: uuid.UUID, data: dict
) -> Account:
    account = await get_account_or_404(db, tenant_id, account_id)
    before = {"name": account.name, "is_active": account.is_active}
    for field, value in data.items():
        if value is not None:
            setattr(account, field, value)
    await _audit(db, tenant_id, user_id, "UPDATE", "account", str(account_id), before, data)
    return account


# ── Journal Entry Service ──────────────────────────────────────────────────────

def _validate_double_entry(lines: list[dict]) -> None:
    """Raises if sum(debit) != sum(credit) — the fundamental accounting invariant."""
    total_debit = sum(Decimal(str(l.get("debit", 0))) for l in lines)
    total_credit = sum(Decimal(str(l.get("credit", 0))) for l in lines)
    if total_debit != total_credit:
        raise HTTPException(
            status_code=422,
            detail=f"El asiento no cuadra: Debe={total_debit:.2f} ≠ Haber={total_credit:.2f}",
        )
    if total_debit == 0:
        raise HTTPException(
            status_code=422,
            detail="El asiento no puede tener Debe=Haber=0",
        )


def _month_to_period(d: date) -> str:
    """Convert a date to a posting period string like 'Mar 2026'."""
    return d.strftime("%b %Y")


async def create_journal_entry(
    db: AsyncSession, tenant_id: uuid.UUID, user_id: uuid.UUID,
    entry_data: dict, lines_data: list[dict],
    status: str = "posted",
) -> JournalEntry:
    """
    Create a journal entry with double-entry validation.
    lines_data items must have: account_number, debit, credit, memo (optional)
    """
    _validate_double_entry(lines_data)

    # Resolve account numbers → account IDs
    resolved_lines = []
    for line_in in lines_data:
        account = await get_account_by_number(db, tenant_id, line_in["account_number"])
        resolved_lines.append({
            "account_id": account.id,
            "debit": Decimal(str(line_in.get("debit", 0))),
            "credit": Decimal(str(line_in.get("credit", 0))),
            "memo": line_in.get("memo"),
        })

    entry = JournalEntry(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        created_by=user_id,
        status=status,
        posting_period=_month_to_period(entry_data["entry_date"]),
        **{k: v for k, v in entry_data.items() if k != "lines"},
    )
    db.add(entry)
    await db.flush()  # Get the ID

    for line_dict in resolved_lines:
        line = JournalLine(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            entry_id=entry.id,
            **line_dict,
        )
        db.add(line)

    await _audit(db, tenant_id, user_id, "CREATE", "journal_entry", str(entry.id),
                 None, {"memo": entry.memo, "lines_count": len(lines_data)})
    logger.info("journal_entry.posted", tenant_id=str(tenant_id),
                entry_id=str(entry.id), period=entry.posting_period)
    return entry


async def void_journal_entry(
    db: AsyncSession, tenant_id: uuid.UUID, user_id: uuid.UUID,
    entry_id: uuid.UUID, reason: str,
) -> JournalEntry:
    """
    Void a posted journal entry by creating a reversal entry.
    The original entry is marked void — it is NEVER deleted (audit trail).
    """
    entry = await _get_journal_entry_or_404(db, tenant_id, entry_id)

    if entry.status == "void":
        raise HTTPException(status_code=409, detail="El asiento ya está anulado")
    if entry.status == "draft":
        raise HTTPException(
            status_code=409,
            detail="No se puede anular un borrador — elimínelo directamente",
        )

    # Mark original as void
    before_status = entry.status
    entry.status = "void"

    # Create reversal entry (swap debit ↔ credit)
    await db.refresh(entry, ["lines"])
    reversal_lines = [
        {
            "account_number": None,  # resolved below
            "_account_id": line.account_id,
            "debit": line.credit,
            "credit": line.debit,
            "memo": f"REVERSO: {line.memo or ''}",
        }
        for line in entry.lines
    ]

    reversal = JournalEntry(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        created_by=user_id,
        entry_date=date.today(),
        posting_period=_month_to_period(date.today()),
        memo=f"ANULACIÓN de asiento #{entry.id} — {reason}",
        status="posted",
        source_module="VOID",
    )
    db.add(reversal)
    await db.flush()

    for rl in reversal_lines:
        db.add(JournalLine(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            entry_id=reversal.id,
            account_id=rl["_account_id"],
            debit=rl["debit"],
            credit=rl["credit"],
            memo=rl["memo"],
        ))

    await _audit(db, tenant_id, user_id, "VOID", "journal_entry", str(entry_id),
                 {"status": before_status}, {"reason": reason, "reversal_id": str(reversal.id)})
    logger.info("journal_entry.voided", entry_id=str(entry_id), reversal_id=str(reversal.id))
    return entry


async def _get_journal_entry_or_404(
    db: AsyncSession, tenant_id: uuid.UUID, entry_id: uuid.UUID
) -> JournalEntry:
    row = (await db.execute(
        select(JournalEntry)
        .where(JournalEntry.id == entry_id, JournalEntry.tenant_id == tenant_id)
        .options(selectinload(JournalEntry.lines))
    )).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Asiento contable no encontrado")
    return row


async def list_journal_entries(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    period: Optional[str] = None,
    status_filter: Optional[str] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    account_number: Optional[str] = None,
    skip: int = 0,
    limit: int = 100,
) -> tuple[list[JournalEntry], int]:
    q = (
        select(JournalEntry)
        .where(JournalEntry.tenant_id == tenant_id)
        .options(selectinload(JournalEntry.lines).selectinload(JournalLine.account))
    )
    if period:
        q = q.where(JournalEntry.posting_period == period)
    if status_filter:
        q = q.where(JournalEntry.status == status_filter)
    if date_from:
        q = q.where(JournalEntry.entry_date >= date_from)
    if date_to:
        q = q.where(JournalEntry.entry_date <= date_to)
    if account_number:
        # Filter entries that have at least one line with this account
        account_sub = select(JournalLine.entry_id).join(
            Account, JournalLine.account_id == Account.id
        ).where(Account.number == account_number, Account.tenant_id == tenant_id)
        q = q.where(JournalEntry.id.in_(account_sub))

    count_q = select(func.count()).select_from(q.subquery())
    total = (await db.execute(count_q)).scalar_one()
    q = q.order_by(JournalEntry.entry_date.desc()).offset(skip).limit(limit)
    rows = (await db.execute(q)).scalars().all()
    return list(rows), total


# ── Invoice Service ────────────────────────────────────────────────────────────

async def create_invoice(
    db: AsyncSession, tenant_id: uuid.UUID, user_id: uuid.UUID, data: dict
) -> Invoice:
    """Issue an invoice and automatically generate the AR journal entry."""
    # Validate customer exists
    customer = (await db.execute(
        select(Customer).where(
            Customer.id == data["customer_id"],
            Customer.tenant_id == tenant_id,
            Customer.is_active == True,
        )
    )).scalar_one_or_none()
    if not customer:
        raise HTTPException(status_code=404, detail="Cliente no encontrado o inactivo")

    # Check credit limit
    if customer.credit_limit:
        ar_balance = await _get_customer_ar_balance(db, tenant_id, data["customer_id"])
        if ar_balance + Decimal(str(data.get("total", 0))) > customer.credit_limit:
            raise HTTPException(
                status_code=422,
                detail=f"Límite de crédito excedido. Disponible: {customer.credit_limit - ar_balance:,.0f}",
            )

    invoice = Invoice(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        posting_period=_month_to_period(data["issue_date"]),
        **data,
    )
    db.add(invoice)
    await db.flush()

    # Auto-generate AR journal entry if status is posted
    if data.get("status", "posted") == "posted":
        await _generate_ar_entry(db, tenant_id, user_id, invoice, customer)

    await _audit(db, tenant_id, user_id, "CREATE", "invoice", str(invoice.id),
                 None, {"number": invoice.invoice_number, "total": str(data.get("total", 0))})
    logger.info("invoice.issued", invoice_id=str(invoice.id), customer_id=str(data["customer_id"]))
    return invoice


async def register_payment(
    db: AsyncSession, tenant_id: uuid.UUID, user_id: uuid.UUID,
    invoice_id: uuid.UUID, payment_account_number: str,
    payment_date: date, notes: Optional[str] = None,
) -> Invoice:
    """Mark invoice as paid and generate the cash receipt journal entry."""
    invoice = await _get_invoice_or_404(db, tenant_id, invoice_id)

    if invoice.status == "paid":
        raise HTTPException(status_code=409, detail="La factura ya está pagada")
    if invoice.status == "void":
        raise HTTPException(status_code=409, detail="No se puede pagar una factura anulada")

    invoice.status = "paid"

    # Debit: Bank/Cash account; Credit: AR account
    ar_account = await _find_ar_account(db, tenant_id)
    cash_account = await get_account_by_number(db, tenant_id, payment_account_number)

    await create_journal_entry(
        db, tenant_id, user_id,
        entry_data={
            "entry_date": payment_date,
            "memo": f"Pago recibido — Factura {invoice.invoice_number}",
            "source_module": "AR",
        },
        lines_data=[
            {"account_number": cash_account.number, "debit": invoice.total, "credit": 0,
             "memo": f"Cobro Factura {invoice.invoice_number}"},
            {"account_number": ar_account.number, "debit": 0, "credit": invoice.total,
             "memo": f"Cancelación CxC Factura {invoice.invoice_number}"},
        ],
    )
    await _audit(db, tenant_id, user_id, "PAY", "invoice", str(invoice_id),
                 {"status": "posted"}, {"paid_date": str(payment_date), "notes": notes})
    logger.info("invoice.paid", invoice_id=str(invoice_id), amount=str(invoice.total))
    return invoice


async def void_invoice(
    db: AsyncSession, tenant_id: uuid.UUID, user_id: uuid.UUID,
    invoice_id: uuid.UUID, reason: str,
) -> Invoice:
    invoice = await _get_invoice_or_404(db, tenant_id, invoice_id)
    if invoice.status == "void":
        raise HTTPException(status_code=409, detail="La factura ya está anulada")
    if invoice.status == "paid":
        raise HTTPException(status_code=409, detail="No se puede anular una factura pagada")

    before = invoice.status
    invoice.status = "void"
    await _audit(db, tenant_id, user_id, "VOID", "invoice", str(invoice_id),
                 {"status": before}, {"reason": reason})
    return invoice


async def _get_invoice_or_404(
    db: AsyncSession, tenant_id: uuid.UUID, invoice_id: uuid.UUID
) -> Invoice:
    row = (await db.execute(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.tenant_id == tenant_id)
    )).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Factura no encontrada")
    return row


async def list_invoices(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    customer_id: Optional[uuid.UUID] = None,
    status_filter: Optional[str] = None,
    period: Optional[str] = None,
    overdue_only: bool = False,
    skip: int = 0,
    limit: int = 100,
) -> tuple[list[Invoice], int]:
    q = (
        select(Invoice)
        .where(Invoice.tenant_id == tenant_id)
        .options(selectinload(Invoice.customer))
    )
    if customer_id:
        q = q.where(Invoice.customer_id == customer_id)
    if status_filter:
        q = q.where(Invoice.status == status_filter)
    if period:
        q = q.where(Invoice.posting_period == period)
    if overdue_only:
        q = q.where(Invoice.due_date < date.today(), Invoice.status == "posted")

    count_q = select(func.count()).select_from(q.subquery())
    total = (await db.execute(count_q)).scalar_one()
    q = q.order_by(Invoice.issue_date.desc()).offset(skip).limit(limit)
    rows = (await db.execute(q)).scalars().all()
    return list(rows), total


# ── Financial Statements ───────────────────────────────────────────────────────

async def get_trial_balance(
    db: AsyncSession, tenant_id: uuid.UUID, period: Optional[str] = None,
    date_to: Optional[date] = None,
) -> list[dict]:
    """
    Trial Balance: sum of debits and credits per account.
    Filters by posting period or up to a date.
    """
    q = (
        select(
            Account.number.label("account_number"),
            Account.name.label("account_name"),
            Account.account_type,
            func.sum(JournalLine.debit).label("total_debit"),
            func.sum(JournalLine.credit).label("total_credit"),
            (func.sum(JournalLine.debit) - func.sum(JournalLine.credit)).label("balance"),
        )
        .select_from(JournalLine)
        .join(Account, JournalLine.account_id == Account.id)
        .join(JournalEntry, JournalLine.entry_id == JournalEntry.id)
        .where(
            JournalLine.tenant_id == tenant_id,
            JournalEntry.status == "posted",
        )
        .group_by(Account.number, Account.name, Account.account_type)
        .order_by(Account.number)
    )
    if period:
        q = q.where(JournalEntry.posting_period == period)
    if date_to:
        q = q.where(JournalEntry.entry_date <= date_to)

    rows = (await db.execute(q)).all()
    return [
        {
            "account_number": r.account_number,
            "account_name": r.account_name,
            "account_type": r.account_type,
            "total_debit": float(r.total_debit or 0),
            "total_credit": float(r.total_credit or 0),
            "balance": float(r.balance or 0),
        }
        for r in rows
    ]


async def get_income_statement(
    db: AsyncSession, tenant_id: uuid.UUID, period: str
) -> dict:
    """
    Income Statement (P&L) for a given period.
    Aggregates Income and Expense account types.

    EBITDA fix (BUG-001): EBITDA = EBIT + estimated D&A.
    D&A is approximated as 5% of operating expenses (same proxy as kpi_engine).
    When a Depreciation/Amortization account type exists, it should be used directly.
    """
    rows = await get_trial_balance(db, tenant_id, period=period)

    income_types   = {"Income", "Other Income"}
    cogs_types     = {"Cost of Goods Sold"}
    expense_types  = {"Expense", "Other Expense"}

    income   = {r["account_name"]: r["balance"]        for r in rows if r["account_type"] in income_types}
    cogs_map = {r["account_name"]: abs(r["balance"])   for r in rows if r["account_type"] in cogs_types}
    expenses = {r["account_name"]: abs(r["balance"])   for r in rows if r["account_type"] in expense_types}
    # D&A accounts (if they exist in the chart of accounts)
    da_map   = {r["account_name"]: abs(r["balance"])   for r in rows
                if r["account_type"] in {"Depreciation", "Amortization", "Depreciation & Amortization"}}

    total_income    = sum(income.values())
    total_cogs      = sum(cogs_map.values())
    total_expenses  = sum(expenses.values())          # Operating expenses excl. COGS
    total_da        = sum(da_map.values())            # Real D&A if available
    all_expenses    = total_cogs + total_expenses

    gross_profit    = total_income - total_cogs
    ebit            = gross_profit - total_expenses

    # EBITDA: prefer real D&A; fall back to 5% of OpEx proxy (same as kpi_engine)
    estimated_da    = total_expenses * 0.05 if not total_da else 0.0
    ebitda          = ebit + total_da + estimated_da

    net_income      = ebit * (1 - 0.27)   # Chile corporate tax rate

    return {
        "period":          period,
        "income":          income,
        "cogs":            cogs_map,
        "expenses":        expenses,
        "depreciation":    da_map,
        "total_income":    total_income,
        "total_cogs":      total_cogs,
        "total_expenses":  total_expenses,
        "gross_profit":    gross_profit,
        "ebit":            ebit,
        "ebitda":          round(ebitda, 2),
        "ebitda_note":     "real" if total_da else "estimated (5% OpEx proxy — no D&A account found)",
        "net_income":      round(net_income, 2),
        "net_margin_pct":  round((net_income / total_income * 100) if total_income else 0.0, 2),
        "ebitda_margin_pct": round((ebitda / total_income * 100) if total_income else 0.0, 2),
    }


async def get_accounts_receivable_aging(
    db: AsyncSession, tenant_id: uuid.UUID,
    as_of: Optional[date] = None,
) -> dict:
    """
    AR Aging report: categorize unpaid invoices by days overdue.
    Buckets: Current, 1-30, 31-60, 61-90, 90+
    """
    as_of = as_of or date.today()

    q = (
        select(
            Invoice.customer_id,
            Invoice.invoice_number,
            Invoice.total,
            Invoice.due_date,
            Customer.company_name,
        )
        .join(Customer, Invoice.customer_id == Customer.id)
        .where(
            Invoice.tenant_id == tenant_id,
            Invoice.status == "posted",
            Invoice.due_date.isnot(None),
        )
    )
    invoices = (await db.execute(q)).all()

    buckets: dict[str, list[dict]] = {
        "current": [], "1_30": [], "31_60": [], "61_90": [], "over_90": []
    }
    totals: dict[str, Decimal] = {k: Decimal(0) for k in buckets}

    for inv in invoices:
        days_overdue = (as_of - inv.due_date).days
        amount = inv.total
        record = {
            "customer": inv.company_name,
            "invoice_number": inv.invoice_number,
            "amount": float(amount),
            "due_date": str(inv.due_date),
            "days_overdue": days_overdue,
        }
        if days_overdue <= 0:
            buckets["current"].append(record)
            totals["current"] += amount
        elif days_overdue <= 30:
            buckets["1_30"].append(record)
            totals["1_30"] += amount
        elif days_overdue <= 60:
            buckets["31_60"].append(record)
            totals["31_60"] += amount
        elif days_overdue <= 90:
            buckets["61_90"].append(record)
            totals["61_90"] += amount
        else:
            buckets["over_90"].append(record)
            totals["over_90"] += amount

    grand_total = sum(totals.values())
    return {
        "as_of": str(as_of),
        "buckets": buckets,
        "totals": {k: float(v) for k, v in totals.items()},
        "grand_total": float(grand_total),
    }


async def get_budget_variance(
    db: AsyncSession, tenant_id: uuid.UUID, period_start: date
) -> list[dict]:
    """Budget vs Actual comparison by account."""
    # Get budgets for the period
    budgets = (await db.execute(
        select(Budget)
        .where(Budget.tenant_id == tenant_id, Budget.period_start == period_start)
        .options(selectinload(Budget.account if hasattr(Budget, "account") else Budget))
    )).scalars().all()

    period_str = _month_to_period(period_start)
    actuals_map = {
        r["account_number"]: r["balance"]
        for r in await get_trial_balance(db, tenant_id, period=period_str)
    }

    result = []
    for budget in budgets:
        # Get account number via join
        acct = (await db.execute(
            select(Account).where(Account.id == budget.account_id, Account.tenant_id == tenant_id)
        )).scalar_one_or_none()
        if not acct:
            continue
        actual = actuals_map.get(acct.number, Decimal(0))
        variance = actual - budget.amount
        result.append({
            "account_number": acct.number,
            "account_name": acct.name,
            "budget": float(budget.amount),
            "actual": float(actual),
            "variance": float(variance),
            "variance_pct": round(float(variance / budget.amount * 100) if budget.amount else 0, 2),
            "status": "G" if abs(variance / budget.amount) < 0.05 else ("Y" if abs(variance / budget.amount) < 0.10 else "R"),
        })
    return sorted(result, key=lambda x: x["account_number"])


# ── Private Helpers ────────────────────────────────────────────────────────────

async def _get_customer_ar_balance(
    db: AsyncSession, tenant_id: uuid.UUID, customer_id: uuid.UUID
) -> Decimal:
    result = (await db.execute(
        select(func.sum(Invoice.total))
        .where(
            Invoice.tenant_id == tenant_id,
            Invoice.customer_id == customer_id,
            Invoice.status == "posted",
        )
    )).scalar_one_or_none()
    return result or Decimal(0)


async def _find_ar_account(db: AsyncSession, tenant_id: uuid.UUID) -> Account:
    """Find the first active Accounts Receivable account."""
    row = (await db.execute(
        select(Account).where(
            Account.tenant_id == tenant_id,
            Account.account_type == "Accounts Receivable",
            Account.is_active == True,
        ).order_by(Account.number).limit(1)
    )).scalar_one_or_none()
    if not row:
        raise HTTPException(
            status_code=422,
            detail="No se encontró cuenta de Cuentas por Cobrar (Accounts Receivable) en el plan de cuentas",
        )
    return row


async def _generate_ar_entry(
    db: AsyncSession, tenant_id: uuid.UUID, user_id: uuid.UUID,
    invoice: Invoice, customer: Customer,
) -> None:
    """Auto-generate the AR debit entry when an invoice is issued.

    FIX (RIESGO-001): IVA / Tax account is now resolved by account_type="Tax"
    instead of hardcoded "2-2100". If no Tax account exists, IVA is skipped
    with a WARNING log (rather than silently dropped).
    """
    try:
        ar_account = await _find_ar_account(db, tenant_id)
        income_account = (await db.execute(
            select(Account).where(
                Account.tenant_id == tenant_id,
                Account.account_type == "Income",
                Account.is_active == True,
            ).order_by(Account.number).limit(1)
        )).scalar_one_or_none()

        if not income_account:
            logger.warning("ar_entry.skipped", invoice_id=str(invoice.id),
                           reason="No Income account found in chart of accounts")
            return

        # Resolve IVA/Tax account by type — NOT hardcoded number
        tax_account = None
        if invoice.tax_amount and invoice.tax_amount > 0:
            tax_account = (await db.execute(
                select(Account).where(
                    Account.tenant_id == tenant_id,
                    Account.account_type.in_(["Tax", "Sales Tax", "IVA", "VAT"]),
                    Account.is_active == True,
                ).order_by(Account.number).limit(1)
            )).scalar_one_or_none()

            if not tax_account:
                logger.warning(
                    "ar_entry.tax_account_missing",
                    invoice_id=str(invoice.id),
                    tax_amount=str(invoice.tax_amount),
                    reason="No Tax/IVA account found — IVA line omitted from AR entry. "
                           "Add an account with type 'Tax' or 'IVA' to the chart of accounts.",
                )

        lines = [
            {"account_number": ar_account.number,
             "debit": invoice.total, "credit": 0,
             "memo": f"CxC Factura {invoice.invoice_number}"},
            {"account_number": income_account.number,
             "debit": 0, "credit": invoice.subtotal,
             "memo": f"Ingresos Factura {invoice.invoice_number}"},
        ]
        if tax_account and invoice.tax_amount and invoice.tax_amount > 0:
            lines.append({
                "account_number": tax_account.number,
                "debit": 0, "credit": invoice.tax_amount,
                "memo": "IVA débito fiscal",
            })

        await create_journal_entry(
            db, tenant_id, user_id,
            entry_data={
                "entry_date":    invoice.issue_date,
                "memo":          f"Factura emitida #{invoice.invoice_number} — {customer.company_name}",
                "source_module": "AR",
            },
            lines_data=lines,
        )
    except HTTPException:
        logger.warning("ar_entry.skipped", invoice_id=str(invoice.id),
                       reason="Cuentas AR o Ingresos no configuradas")


async def _audit(
    db: AsyncSession, tenant_id: uuid.UUID, user_id: uuid.UUID,
    action: str, resource_type: str, resource_id: str,
    before: Optional[dict], after: Optional[dict],
) -> None:
    log = AuditLog(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        before_data=before,
        after_data=after,
    )
    db.add(log)
