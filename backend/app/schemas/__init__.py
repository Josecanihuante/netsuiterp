"""NexusERP — Pydantic v2 Schemas"""
from __future__ import annotations
from datetime import datetime, date
from decimal import Decimal
from typing import Optional, List, Any
import uuid

from pydantic import BaseModel, EmailStr, Field, model_validator


# ── Base ───────────────────────────────────────────────────────────────────────
class BaseSchema(BaseModel):
    model_config = {"from_attributes": True}


# ── Auth ───────────────────────────────────────────────────────────────────────
class TenantCreate(BaseSchema):
    name: str = Field(..., min_length=2, max_length=200)
    slug: str = Field(..., min_length=2, max_length=100, pattern=r"^[a-z0-9-]+$")
    country: str = "CL"
    currency: str = "CLP"
    tax_id: Optional[str] = None


class TenantOut(BaseSchema):
    id: uuid.UUID
    name: str
    slug: str
    country: str
    currency: str
    is_active: bool
    plan: str
    created_at: datetime


class UserRegister(BaseSchema):
    tenant_name: str
    tenant_slug: str
    full_name: str
    email: EmailStr
    password: str = Field(..., min_length=8)


class UserLogin(BaseSchema):
    email: EmailStr
    password: str


class TokenResponse(BaseSchema):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: "UserOut"


class UserOut(BaseSchema):
    id: uuid.UUID
    email: str
    full_name: str
    role: str
    is_active: bool
    tenant_id: uuid.UUID


class UserCreate(BaseSchema):
    email: EmailStr
    full_name: str
    password: str = Field(..., min_length=8)
    role: str = "viewer"


# ── Account ────────────────────────────────────────────────────────────────────
class AccountCreate(BaseSchema):
    external_id: Optional[str] = None
    number: str = Field(..., min_length=1, max_length=20)
    name: str = Field(..., min_length=1, max_length=200)
    account_type: str
    parent_id: Optional[uuid.UUID] = None
    currency: str = "CLP"
    description: Optional[str] = None


class AccountOut(BaseSchema):
    id: uuid.UUID
    external_id: Optional[str]
    number: str
    name: str
    account_type: str
    currency: str
    is_active: bool
    created_at: datetime


class AccountUpdate(BaseSchema):
    name: Optional[str] = None
    account_type: Optional[str] = None
    is_active: Optional[bool] = None
    description: Optional[str] = None


# ── Journal ────────────────────────────────────────────────────────────────────
class JournalLineIn(BaseSchema):
    account_number: str  # Resolved to account_id on server
    debit: Decimal = Decimal("0")
    credit: Decimal = Decimal("0")
    memo: Optional[str] = None

    @model_validator(mode="after")
    def check_debit_or_credit(self):
        if self.debit == 0 and self.credit == 0:
            raise ValueError("Línea debe tener Debe o Haber > 0")
        if self.debit > 0 and self.credit > 0:
            raise ValueError("Línea no puede tener Debe y Haber simultáneamente")
        return self


class JournalEntryCreate(BaseSchema):
    external_id: Optional[str] = None
    entry_date: date
    memo: str
    source_module: str = "MANUAL"
    lines: List[JournalLineIn] = Field(..., min_length=2)

    @model_validator(mode="after")
    def check_balanced(self):
        total_debit = sum(l.debit for l in self.lines)
        total_credit = sum(l.credit for l in self.lines)
        if abs(total_debit - total_credit) > Decimal("0.01"):
            raise ValueError(f"Asiento descuadrado: Debe={total_debit} ≠ Haber={total_credit}")
        return self


class JournalLineOut(BaseSchema):
    id: uuid.UUID
    account_id: uuid.UUID
    debit: Decimal
    credit: Decimal
    memo: Optional[str]


class JournalEntryOut(BaseSchema):
    id: uuid.UUID
    external_id: Optional[str]
    entry_date: date
    posting_period: str
    memo: str
    status: str
    source_module: str
    lines: List[JournalLineOut] = []
    created_at: datetime


# ── Customer ───────────────────────────────────────────────────────────────────
class CustomerCreate(BaseSchema):
    external_id: Optional[str] = None
    company_name: str = Field(..., min_length=1, max_length=200)
    tax_id: Optional[str] = None
    segment: str = "PYME"
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    city: Optional[str] = None
    country: str = "CL"
    currency: str = "CLP"
    payment_terms: Optional[str] = None
    credit_limit: Optional[Decimal] = None


class CustomerOut(BaseSchema):
    id: uuid.UUID
    external_id: Optional[str]
    company_name: str
    tax_id: Optional[str]
    segment: str
    email: Optional[str]
    city: Optional[str]
    country: str
    currency: str
    credit_limit: Optional[Decimal]
    is_active: bool
    created_at: datetime


class CustomerUpdate(BaseSchema):
    company_name: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    credit_limit: Optional[Decimal] = None
    is_active: Optional[bool] = None


# ── Invoice ────────────────────────────────────────────────────────────────────
class InvoiceCreate(BaseSchema):
    external_id: Optional[str] = None
    customer_external_id: str
    invoice_number: str
    issue_date: date
    due_date: Optional[date] = None
    product: Optional[str] = None
    quantity: Optional[int] = None
    unit_price: Optional[Decimal] = None
    subtotal: Decimal
    tax_amount: Decimal = Decimal("0")
    total: Decimal
    currency: str = "CLP"
    memo: Optional[str] = None


class InvoiceOut(BaseSchema):
    id: uuid.UUID
    external_id: Optional[str]
    invoice_number: str
    issue_date: date
    due_date: Optional[date]
    posting_period: str
    product: Optional[str]
    quantity: Optional[int]
    subtotal: Decimal
    tax_amount: Decimal
    total: Decimal
    currency: str
    status: str
    customer_id: uuid.UUID
    created_at: datetime


# ── BSC ────────────────────────────────────────────────────────────────────────
class BscIndicatorCreate(BaseSchema):
    code: str
    name: str
    perspective: str
    unit: Optional[str] = None
    target_value: Optional[Decimal] = None
    objective: Optional[str] = None


class BscMeasurementCreate(BaseSchema):
    indicator_id: uuid.UUID
    measurement_date: date
    actual_value: Decimal
    target_value: Optional[Decimal] = None
    traffic_light: Optional[str] = None
    notes: Optional[str] = None


class BscIndicatorOut(BaseSchema):
    id: uuid.UUID
    code: str
    name: str
    perspective: str
    unit: Optional[str]
    target_value: Optional[Decimal]
    objective: Optional[str]
    is_active: bool


class BscMeasurementOut(BaseSchema):
    id: uuid.UUID
    indicator_id: uuid.UUID
    measurement_date: date
    actual_value: Decimal
    target_value: Optional[Decimal]
    traffic_light: Optional[str]
    notes: Optional[str]


# ── Budget ─────────────────────────────────────────────────────────────────────
class BudgetCreate(BaseSchema):
    period_start: date
    amount: Decimal
    actual_amount: Optional[Decimal] = None
    budget_type: str = "ORIGINAL"
    currency: str = "CLP"
    notes: Optional[str] = None


class BudgetOut(BaseSchema):
    id: uuid.UUID
    period_start: date
    amount: Decimal
    actual_amount: Optional[Decimal]
    budget_type: str
    currency: str


# ── Pagination ─────────────────────────────────────────────────────────────────
class PaginatedResponse(BaseSchema):
    items: List[Any]
    total: int
    page: int
    page_size: int
    pages: int


# ── Import ─────────────────────────────────────────────────────────────────────
class ImportJobOut(BaseSchema):
    id: uuid.UUID
    module: str
    filename: str
    status: str
    total_rows: int
    processed_rows: int
    error_rows: int
    errors: Optional[list]
    created_at: datetime
    completed_at: Optional[datetime]
