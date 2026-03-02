"""
NexusERP — SQLAlchemy Models
All tables include tenant_id for multi-tenant isolation.
RLS policies enforce tenant boundaries at DB level.
"""
import uuid
from datetime import datetime, date
from decimal import Decimal
from typing import Optional, List

from sqlalchemy import (
    String, Text, Boolean, Integer, Numeric, Date, DateTime,
    ForeignKey, UniqueConstraint, Index, JSON, Enum as SAEnum,
    func, text,
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

# ── Mixins ─────────────────────────────────────────────────────────────────────
class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class TenantMixin:
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)


# ── Tenant (Company) ───────────────────────────────────────────────────────────
class Tenant(Base, TimestampMixin):
    __tablename__ = "tenants"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    country: Mapped[str] = mapped_column(String(3), default="CL")  # ISO 3166
    currency: Mapped[str] = mapped_column(String(3), default="CLP")
    tax_id: Mapped[Optional[str]] = mapped_column(String(20))  # RUT empresa
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    plan: Mapped[str] = mapped_column(String(20), default="starter")  # starter|pro|enterprise
    settings: Mapped[dict] = mapped_column(JSONB, default=dict)

    users: Mapped[List["User"]] = relationship(back_populates="tenant")


# ── User ───────────────────────────────────────────────────────────────────────
class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), default="viewer")  # owner|admin|accountant|analyst|viewer
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_login: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    tenant: Mapped["Tenant"] = relationship(back_populates="users")
    audit_logs: Mapped[List["AuditLog"]] = relationship(back_populates="user")

    __table_args__ = (
        UniqueConstraint("tenant_id", "email", name="uq_user_tenant_email"),
        Index("ix_users_tenant_email", "tenant_id", "email"),
    )


# ── Chart of Accounts ──────────────────────────────────────────────────────────
class Account(Base, TenantMixin, TimestampMixin):
    __tablename__ = "accounts"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    external_id: Mapped[Optional[str]] = mapped_column(String(50))
    number: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    account_type: Mapped[str] = mapped_column(String(40), nullable=False)  # NetSuite types
    parent_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("accounts.id"))
    currency: Mapped[str] = mapped_column(String(3), default="CLP")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    description: Mapped[Optional[str]] = mapped_column(Text)

    parent: Mapped[Optional["Account"]] = relationship(remote_side="Account.id")
    journal_lines: Mapped[List["JournalLine"]] = relationship(back_populates="account")

    __table_args__ = (
        UniqueConstraint("tenant_id", "number", name="uq_account_tenant_number"),
        Index("ix_accounts_tenant", "tenant_id"),
    )


# ── Journal Entry (Asiento Contable) ──────────────────────────────────────────
class JournalEntry(Base, TenantMixin, TimestampMixin):
    __tablename__ = "journal_entries"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    external_id: Mapped[Optional[str]] = mapped_column(String(50))
    entry_date: Mapped[date] = mapped_column(Date, nullable=False)
    posting_period: Mapped[str] = mapped_column(String(20), nullable=False)  # "Jan 2025"
    memo: Mapped[str] = mapped_column(String(500), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="posted")  # draft|posted|void
    source_module: Mapped[str] = mapped_column(String(30), default="MANUAL")  # AR|AP|MANUAL|PAYROLL
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))

    lines: Mapped[List["JournalLine"]] = relationship(back_populates="entry", cascade="all, delete-orphan")

    __table_args__ = (
        Index("ix_je_tenant_date", "tenant_id", "entry_date"),
        Index("ix_je_tenant_period", "tenant_id", "posting_period"),
    )


class JournalLine(Base, TenantMixin):
    __tablename__ = "journal_lines"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    entry_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("journal_entries.id"), nullable=False)
    account_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("accounts.id"), nullable=False)
    debit: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=0)
    credit: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=0)
    memo: Mapped[Optional[str]] = mapped_column(String(300))

    entry: Mapped["JournalEntry"] = relationship(back_populates="lines")
    account: Mapped["Account"] = relationship(back_populates="journal_lines")

    __table_args__ = (
        Index("ix_jl_tenant_entry", "tenant_id", "entry_id"),
        Index("ix_jl_tenant_account", "tenant_id", "account_id"),
    )


# ── Customer ───────────────────────────────────────────────────────────────────
class Customer(Base, TenantMixin, TimestampMixin):
    __tablename__ = "customers"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    external_id: Mapped[Optional[str]] = mapped_column(String(50))
    company_name: Mapped[str] = mapped_column(String(200), nullable=False)
    tax_id: Mapped[Optional[str]] = mapped_column(String(20))  # RUT/RFC
    segment: Mapped[str] = mapped_column(String(30), default="PYME")
    email: Mapped[Optional[str]] = mapped_column(String(255))
    phone: Mapped[Optional[str]] = mapped_column(String(30))
    city: Mapped[Optional[str]] = mapped_column(String(100))
    country: Mapped[str] = mapped_column(String(3), default="CL")
    currency: Mapped[str] = mapped_column(String(3), default="CLP")
    payment_terms: Mapped[Optional[str]] = mapped_column(String(50))
    credit_limit: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 2))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    invoices: Mapped[List["Invoice"]] = relationship(back_populates="customer")

    __table_args__ = (
        UniqueConstraint("tenant_id", "external_id", name="uq_customer_tenant_ext_id"),
        Index("ix_customers_tenant", "tenant_id"),
    )


# ── Invoice ────────────────────────────────────────────────────────────────────
class Invoice(Base, TenantMixin, TimestampMixin):
    __tablename__ = "invoices"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    external_id: Mapped[Optional[str]] = mapped_column(String(50))
    customer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("customers.id"), nullable=False)
    invoice_number: Mapped[str] = mapped_column(String(50), nullable=False)
    issue_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[Optional[date]] = mapped_column(Date)
    posting_period: Mapped[str] = mapped_column(String(20))
    product: Mapped[Optional[str]] = mapped_column(String(200))
    quantity: Mapped[Optional[int]] = mapped_column(Integer)
    unit_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 2))
    subtotal: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=0)
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=0)
    total: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=0)
    currency: Mapped[str] = mapped_column(String(3), default="CLP")
    status: Mapped[str] = mapped_column(String(20), default="posted")  # draft|posted|paid|void
    memo: Mapped[Optional[str]] = mapped_column(String(300))

    customer: Mapped["Customer"] = relationship(back_populates="invoices")

    __table_args__ = (
        UniqueConstraint("tenant_id", "invoice_number", name="uq_invoice_tenant_number"),
        Index("ix_invoices_tenant_date", "tenant_id", "issue_date"),
        Index("ix_invoices_tenant_customer", "tenant_id", "customer_id"),
    )


# ── BSC KPI ────────────────────────────────────────────────────────────────────
class BscIndicator(Base, TenantMixin, TimestampMixin):
    __tablename__ = "bsc_indicators"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    perspective: Mapped[str] = mapped_column(String(30), nullable=False)  # Financiera|Clientes|Procesos|Aprendizaje
    unit: Mapped[Optional[str]] = mapped_column(String(20))
    target_value: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 4))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    objective: Mapped[Optional[str]] = mapped_column(String(300))

    measurements: Mapped[List["BscMeasurement"]] = relationship(back_populates="indicator", cascade="all, delete-orphan")

    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_bsc_indicator_tenant_code"),
    )


class BscMeasurement(Base, TenantMixin):
    __tablename__ = "bsc_measurements"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    indicator_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("bsc_indicators.id"), nullable=False)
    measurement_date: Mapped[date] = mapped_column(Date, nullable=False)
    actual_value: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    target_value: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 4))
    traffic_light: Mapped[Optional[str]] = mapped_column(String(1))  # G|Y|R
    notes: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    indicator: Mapped["BscIndicator"] = relationship(back_populates="measurements")

    __table_args__ = (
        Index("ix_bsc_measurements_tenant_indicator", "tenant_id", "indicator_id"),
        Index("ix_bsc_measurements_tenant_date", "tenant_id", "measurement_date"),
    )


# ── Budget ─────────────────────────────────────────────────────────────────────
class Budget(Base, TenantMixin, TimestampMixin):
    __tablename__ = "budgets"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    account_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("accounts.id"))
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    actual_amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 2))
    budget_type: Mapped[str] = mapped_column(String(20), default="ORIGINAL")  # ORIGINAL|REVISED|FORECAST
    currency: Mapped[str] = mapped_column(String(3), default="CLP")
    notes: Mapped[Optional[str]] = mapped_column(Text)

    __table_args__ = (
        Index("ix_budgets_tenant_period", "tenant_id", "period_start"),
    )


# ── Audit Log ──────────────────────────────────────────────────────────────────
class AuditLog(Base, TenantMixin):
    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(50), nullable=False)  # CREATE|UPDATE|DELETE|LOGIN|IMPORT
    resource_type: Mapped[str] = mapped_column(String(50), nullable=False)
    resource_id: Mapped[Optional[str]] = mapped_column(String(100))
    before_data: Mapped[Optional[dict]] = mapped_column(JSONB)
    after_data: Mapped[Optional[dict]] = mapped_column(JSONB)
    ip_address: Mapped[Optional[str]] = mapped_column(String(45))
    user_agent: Mapped[Optional[str]] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped[Optional["User"]] = relationship(back_populates="audit_logs")

    __table_args__ = (
        Index("ix_audit_tenant_created", "tenant_id", "created_at"),
        Index("ix_audit_tenant_resource", "tenant_id", "resource_type"),
    )


# ── Import Job ─────────────────────────────────────────────────────────────────
class ImportJob(Base, TenantMixin, TimestampMixin):
    __tablename__ = "import_jobs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    module: Mapped[str] = mapped_column(String(30), nullable=False)
    filename: Mapped[str] = mapped_column(String(300), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending|running|done|error
    total_rows: Mapped[int] = mapped_column(Integer, default=0)
    processed_rows: Mapped[int] = mapped_column(Integer, default=0)
    error_rows: Mapped[int] = mapped_column(Integer, default=0)
    errors: Mapped[Optional[list]] = mapped_column(JSONB)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
