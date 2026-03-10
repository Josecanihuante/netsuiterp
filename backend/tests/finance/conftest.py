"""
conftest.py — Shared pytest fixtures for finance module tests
NexusERP · QA Engineering · 2026-03-09

Strategy:
  - Fixtures use factory-boy-style async helpers
  - All DB operations use SQLAlchemy AsyncSession with rollback isolation
  - Each test gets a clean transaction rolled back after execution
  - HTTP layer tests use FastAPI's httpx AsyncClient

Test pyramid coverage:
  Unit (60%): finance_service pure functions, validation logic
  Integration (30%): service + DB interaction via test DB
  API (10%): E2E API calls through FastAPI router
"""
import uuid
import pytest
import pytest_asyncio
from decimal import Decimal
from datetime import date, timedelta
from typing import AsyncIterator
from unittest.mock import AsyncMock, MagicMock

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from fastapi import HTTPException


# ── In-memory SQLite for unit tests ─────────────────────────────────────────

DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture(scope="function")
async def db() -> AsyncIterator[AsyncSession]:
    """
    Async DB session using SQLite in-memory.
    Each test function gets a clean session → full isolation.
    """
    engine = create_async_engine(DATABASE_URL, echo=False)
    # Import here to avoid circular imports in real project
    # from app.core.database import Base
    # async with engine.begin() as conn:
    #     await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        yield session
        await session.rollback()
    await engine.dispose()


# ── Mock DB session (pure unit tests with no DB needed) ───────────────────────

@pytest.fixture
def mock_db():
    """AsyncSession mock for pure unit tests where DB queries are mocked."""
    session = AsyncMock(spec=AsyncSession)
    session.execute = AsyncMock()
    session.add = MagicMock()
    session.flush = AsyncMock()
    session.refresh = AsyncMock()
    return session


# ── Tenant / User fixtures ────────────────────────────────────────────────────

@pytest.fixture
def tenant_id() -> uuid.UUID:
    return uuid.UUID("00000000-0000-0000-0000-000000000001")


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.UUID("00000000-0000-0000-0000-000000000002")


@pytest.fixture
def other_tenant_id() -> uuid.UUID:
    """A different tenant — used for isolation/IDOR tests."""
    return uuid.UUID("00000000-0000-0000-0000-000000000099")


# ── Account fixtures ──────────────────────────────────────────────────────────

@pytest.fixture
def make_account():
    """Factory for creating Account mock objects."""
    def _make(
        number: str = "1-1100",
        name: str = "Caja",
        account_type: str = "Bank",
        is_active: bool = True,
        tenant_id: uuid.UUID = uuid.UUID("00000000-0000-0000-0000-000000000001"),
    ):
        acct = MagicMock()
        acct.id = uuid.uuid4()
        acct.number = number
        acct.name = name
        acct.account_type = account_type
        acct.is_active = is_active
        acct.tenant_id = tenant_id
        return acct
    return _make


@pytest.fixture
def cash_account(make_account):
    return make_account("1-1100", "Efectivo", "Bank")


@pytest.fixture
def ar_account(make_account):
    return make_account("1-1200", "Cuentas por Cobrar", "Accounts Receivable")


@pytest.fixture
def income_account(make_account):
    return make_account("4-1000", "Ingresos por Ventas", "Income")


@pytest.fixture
def expense_account(make_account):
    return make_account("5-1000", "Costo de Ventas", "Cost of Goods Sold")


# ── Customer fixtures ─────────────────────────────────────────────────────────

@pytest.fixture
def make_customer():
    def _make(
        company_name: str = "Empresa ABC Ltda.",
        credit_limit: Decimal = Decimal("5000000"),
        is_active: bool = True,
        tenant_id: uuid.UUID = uuid.UUID("00000000-0000-0000-0000-000000000001"),
    ):
        customer = MagicMock()
        customer.id = uuid.uuid4()
        customer.company_name = company_name
        customer.credit_limit = credit_limit
        customer.is_active = is_active
        customer.tenant_id = tenant_id
        return customer
    return _make


@pytest.fixture
def customer(make_customer):
    return make_customer()


@pytest.fixture
def customer_no_credit_limit(make_customer):
    return make_customer(credit_limit=None)


# ── Invoice fixtures ──────────────────────────────────────────────────────────

@pytest.fixture
def make_invoice(customer, tenant_id):
    def _make(
        status: str = "posted",
        total: Decimal = Decimal("1190000"),
        subtotal: Decimal = Decimal("1000000"),
        tax_amount: Decimal = Decimal("190000"),
        days_until_due: int = 30,
    ):
        inv = MagicMock()
        inv.id = uuid.uuid4()
        inv.tenant_id = tenant_id
        inv.customer_id = customer.id
        inv.status = status
        inv.total = total
        inv.subtotal = subtotal
        inv.tax_amount = tax_amount
        inv.invoice_number = "F-2026-0001"
        inv.issue_date = date.today()
        inv.due_date = date.today() + timedelta(days=days_until_due)
        inv.posting_period = "Mar 2026"
        return inv
    return _make


@pytest.fixture
def posted_invoice(make_invoice):
    return make_invoice(status="posted")


@pytest.fixture
def paid_invoice(make_invoice):
    return make_invoice(status="paid")


@pytest.fixture
def overdue_invoice(make_invoice):
    return make_invoice(status="posted", days_until_due=-45)  # 45 days past due


# ── Journal Entry fixtures ─────────────────────────────────────────────────────

@pytest.fixture
def balanced_lines():
    """A perfectly balanced set of journal lines (debit=credit=1,000,000)."""
    return [
        {"account_number": "1-1200", "debit": 1_000_000, "credit": 0,    "memo": "CxC Factura"},
        {"account_number": "4-1000", "debit": 0,          "credit": 1_000_000, "memo": "Ingresos"},
    ]


@pytest.fixture
def unbalanced_lines():
    """Lines where debit ≠ credit — should raise 422."""
    return [
        {"account_number": "1-1200", "debit": 1_000_000, "credit": 0},
        {"account_number": "4-1000", "debit": 0,          "credit": 900_000},  # Off by 100K
    ]


@pytest.fixture
def zero_lines():
    """Lines with all-zero amounts — should raise 422."""
    return [
        {"account_number": "1-1200", "debit": 0, "credit": 0},
        {"account_number": "4-1000", "debit": 0, "credit": 0},
    ]
