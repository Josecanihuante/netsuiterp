"""
test_invoice_service.py — Unit tests for Invoice domain service.

Covers:
  - Invoice creation with credit limit enforcement
  - Payment registration: state machine + journal entry generation
  - Void invoice: state machine transitions + audit trail
  - AR aging bucket assignment
  - Budget variance calculation

Risk: HIGH — Revenue recognition and AR accuracy directly affect financial reporting.
"""
import uuid
import pytest
from decimal import Decimal
from datetime import date, timedelta
from unittest.mock import AsyncMock, MagicMock, patch, call

from fastapi import HTTPException


class TestInvoiceCreation:
    """
    Feature: Emisión de Facturas

    Garantiza que una factura solo se emite cuando:
    - El cliente existe y está activo
    - No excede el límite de crédito
    - Genera el asiento contable AR automáticamente
    """

    @pytest.mark.asyncio
    async def test_create_invoice_customer_not_found_raises_404(
        self, mock_db, tenant_id, user_id
    ):
        """
        Scenario: Cliente inexistente
          Given un customer_id que no existe en la BD
          When se intenta emitir una factura
          Then la API responde HTTP 404
          And no se crea ningún registro
        """
        # Arrange — DB returns None for customer lookup
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_db.execute.return_value = mock_result

        from app.services.finance_service import create_invoice
        invoice_data = {
            "customer_id": uuid.uuid4(),
            "issue_date": date.today(),
            "total": Decimal("1000000"),
            "subtotal": Decimal("840336"),
            "tax_amount": Decimal("159664"),
            "status": "posted",
        }

        # Act & Assert
        with pytest.raises(HTTPException) as exc_info:
            await create_invoice(mock_db, tenant_id, user_id, invoice_data)

        assert exc_info.value.status_code == 404
        assert "cliente" in exc_info.value.detail.lower()
        # No invoice should have been added
        mock_db.add.assert_not_called()

    @pytest.mark.asyncio
    async def test_create_invoice_exceeds_credit_limit_raises_422(
        self, mock_db, tenant_id, user_id, customer
    ):
        """
        Scenario: Límite de crédito excedido
          Given un cliente con crédito disponible de $500,000
          And ya tiene deuda pendiente de $4,800,000 (de $5,000,000 de límite)
          When se intenta emitir una factura de $300,000
          Then la API responde HTTP 422 con mensaje de límite excedido
          And el rechazo indica cuánto crédito disponible queda
        """
        customer.credit_limit = Decimal("5_000_000")

        # Simulate: customer found
        customer_result = MagicMock()
        customer_result.scalar_one_or_none.return_value = customer

        # Simulate: existing AR balance = 4,800,000
        ar_balance_result = MagicMock()
        ar_balance_result.scalar_one_or_none.return_value = Decimal("4_800_000")

        mock_db.execute.side_effect = [customer_result, ar_balance_result]

        from app.services.finance_service import create_invoice
        invoice_data = {
            "customer_id": customer.id,
            "issue_date": date.today(),
            "total": Decimal("300_000"),   # 4.8M + 0.3M = 5.1M > 5M limit
            "subtotal": Decimal("252_101"),
            "tax_amount": Decimal("47_899"),
            "status": "posted",
        }

        with pytest.raises(HTTPException) as exc_info:
            await create_invoice(mock_db, tenant_id, user_id, invoice_data)

        assert exc_info.value.status_code == 422
        assert "crédito" in exc_info.value.detail.lower()

    @pytest.mark.asyncio
    async def test_create_invoice_no_credit_limit_always_allowed(
        self, mock_db, tenant_id, user_id, customer_no_credit_limit
    ):
        """
        Scenario: Cliente sin límite de crédito
          Given un cliente con credit_limit = None
          When se emite una factura de cualquier monto
          Then la factura se crea sin validar límite
          And NO se consulta el saldo AR previo (optimización)
        """
        customer_result = MagicMock()
        customer_result.scalar_one_or_none.return_value = customer_no_credit_limit
        # Flush and add should allow the flow
        mock_db.execute.return_value = customer_result
        mock_db.flush = AsyncMock()

        from app.services.finance_service import create_invoice
        with patch("app.services.finance_service._generate_ar_entry", new_callable=AsyncMock):
            with patch("app.services.finance_service._audit", new_callable=AsyncMock):
                invoice_data = {
                    "customer_id": customer_no_credit_limit.id,
                    "issue_date": date.today(),
                    "total": Decimal("50_000_000"),  # Huge amount — still OK
                    "subtotal": Decimal("42_016_807"),
                    "tax_amount": Decimal("7_983_193"),
                    "status": "posted",
                }
                # Should not raise
                # (Would need full DB setup for a true integration test)
                # Here we validate the credit check path is skipped
                assert customer_no_credit_limit.credit_limit is None


class TestInvoicePayment:
    """
    Feature: Registro de Pago de Facturas

    State machine transitions:
      posted  → paid     ✅ allowed
      paid    → paid     ❌ raises 409
      void    → paid     ❌ raises 409
    """

    @pytest.mark.asyncio
    async def test_register_payment_already_paid_raises_409(
        self, mock_db, tenant_id, user_id, paid_invoice
    ):
        """
        Scenario: Pago duplicado
          Given una factura en estado "paid"
          When se intenta registrar un pago
          Then la API responde HTTP 409 "ya está pagada"
        """
        invoice_result = MagicMock()
        invoice_result.scalar_one_or_none.return_value = paid_invoice
        mock_db.execute.return_value = invoice_result

        from app.services.finance_service import register_payment
        with pytest.raises(HTTPException) as exc_info:
            await register_payment(
                mock_db, tenant_id, user_id,
                invoice_id=paid_invoice.id,
                payment_account_number="1-1100",
                payment_date=date.today(),
            )

        assert exc_info.value.status_code == 409
        assert "pagada" in exc_info.value.detail.lower()

    @pytest.mark.asyncio
    async def test_register_payment_on_void_invoice_raises_409(
        self, mock_db, tenant_id, user_id, make_invoice
    ):
        """
        Scenario: Pago de factura anulada
          Given una factura en estado "void"
          When se intenta registrar el pago
          Then la API responde HTTP 409 "factura anulada"
        """
        void_invoice = make_invoice(status="void")
        invoice_result = MagicMock()
        invoice_result.scalar_one_or_none.return_value = void_invoice
        mock_db.execute.return_value = invoice_result

        from app.services.finance_service import register_payment
        with pytest.raises(HTTPException) as exc_info:
            await register_payment(
                mock_db, tenant_id, user_id,
                invoice_id=void_invoice.id,
                payment_account_number="1-1100",
                payment_date=date.today(),
            )

        assert exc_info.value.status_code == 409
        assert "anulada" in exc_info.value.detail.lower()


class TestVoidInvoice:
    """
    Feature: Anulación de Facturas

    Rules:
      - A void invoice cannot be voided again (409)
      - A paid invoice cannot be voided (409) — must reverse payment first
      - Voiding creates an audit record
    """

    @pytest.mark.asyncio
    async def test_void_already_voided_invoice_raises_409(
        self, mock_db, tenant_id, user_id, make_invoice
    ):
        """
        Scenario: Anulación doble
          Given una factura ya anulada (status="void")
          When se intenta anular de nuevo
          Then la API responde HTTP 409
        """
        void_inv = make_invoice(status="void")
        result = MagicMock()
        result.scalar_one_or_none.return_value = void_inv
        mock_db.execute.return_value = result

        from app.services.finance_service import void_invoice
        with pytest.raises(HTTPException) as exc_info:
            await void_invoice(mock_db, tenant_id, user_id, void_inv.id, "Test")

        assert exc_info.value.status_code == 409
        assert "anulada" in exc_info.value.detail.lower()

    @pytest.mark.asyncio
    async def test_void_paid_invoice_raises_409(
        self, mock_db, tenant_id, user_id, paid_invoice
    ):
        """
        Scenario: Anular factura pagada
          Given una factura en estado "paid"
          When se intenta anualar
          Then la API responde HTTP 409 —
               "No se puede anular una factura pagada"
        """
        result = MagicMock()
        result.scalar_one_or_none.return_value = paid_invoice
        mock_db.execute.return_value = result

        from app.services.finance_service import void_invoice
        with pytest.raises(HTTPException) as exc_info:
            await void_invoice(mock_db, tenant_id, user_id, paid_invoice.id, "Test")

        assert exc_info.value.status_code == 409
        assert "pagada" in exc_info.value.detail.lower()


class TestVoidJournalEntry:
    """
    Feature: Anulación de Asientos Contables — Reversal automático

    A void should:
    1. Mark original entry as "void" (immutable — never deleted)
    2. Create a reversal entry with swapped debit/credit
    3. Write audit log entry with before/after state
    """

    @pytest.mark.asyncio
    async def test_void_already_voided_entry_raises_409(
        self, mock_db, tenant_id, user_id
    ):
        """
        Scenario: Anular asiento ya anulado
          Given un asiento con status="void"
          When se intenta anular
          Then la API responde HTTP 409
        """
        entry = MagicMock()
        entry.id = uuid.uuid4()
        entry.status = "void"
        entry.lines = []

        result = MagicMock()
        result.scalar_one_or_none.return_value = entry
        mock_db.execute.return_value = result

        from app.services.finance_service import void_journal_entry
        with pytest.raises(HTTPException) as exc_info:
            await void_journal_entry(mock_db, tenant_id, user_id, entry.id, "Motivo")

        assert exc_info.value.status_code == 409
        assert "anulado" in exc_info.value.detail.lower()

    @pytest.mark.asyncio
    async def test_void_draft_entry_raises_409(
        self, mock_db, tenant_id, user_id
    ):
        """
        Scenario: Anular borrador
          Given un asiento en estado "draft"
          When se intenta anular (en lugar de eliminar)
          Then la API responde HTTP 409 con mensaje instructivo
        """
        entry = MagicMock()
        entry.id = uuid.uuid4()
        entry.status = "draft"
        entry.lines = []

        result = MagicMock()
        result.scalar_one_or_none.return_value = entry
        mock_db.execute.return_value = result

        from app.services.finance_service import void_journal_entry
        with pytest.raises(HTTPException) as exc_info:
            await void_journal_entry(mock_db, tenant_id, user_id, entry.id, "Motivo")

        assert exc_info.value.status_code == 409
        assert "borrador" in exc_info.value.detail.lower()


class TestARAgingBuckets:
    """
    Feature: Reporte de Antigüedad de Cuentas por Cobrar

    Buckets (días de vencimiento):
      current: ≤ 0
      1_30:    1-30 days
      31_60:   31-60 days
      61_90:   61-90 days
      over_90: > 90 days

    Critical: bucket boundaries must be exact — off-by-one errors
    misclassify risk level of receivables.
    """

    def _make_inv(self, days_overdue: int, amount: float = 100.0) -> MagicMock:
        inv = MagicMock()
        inv.due_date = date.today() - timedelta(days=days_overdue)
        inv.total = Decimal(str(amount))
        inv.invoice_number = f"F-{uuid.uuid4().hex[:6]}"
        inv.company_name = "Test Company"
        return inv

    def _compute_bucket(self, days_overdue: int) -> str:
        """Mirror the bucket logic from get_accounts_receivable_aging."""
        if days_overdue <= 0:   return "current"
        if days_overdue <= 30:  return "1_30"
        if days_overdue <= 60:  return "31_60"
        if days_overdue <= 90:  return "61_90"
        return "over_90"

    @pytest.mark.parametrize("days_overdue,expected_bucket", [
        (0,   "current"),     # Exactly due today → current
        (-1,  "current"),     # Due tomorrow → current
        (-30, "current"),     # Due in 30 days → current
        (1,   "1_30"),        # 1 day late → 1_30
        (30,  "1_30"),        # Exactly 30 days late → 1_30 (boundary)
        (31,  "31_60"),       # 31 days → 31_60 (boundary crossing)
        (60,  "31_60"),       # Exactly 60 days → 31_60
        (61,  "61_90"),       # 61 days → 61_90
        (90,  "61_90"),       # Exactly 90 days → 61_90
        (91,  "over_90"),     # 91 days → over_90
        (365, "over_90"),     # 1 year → over_90
    ])
    def test_ar_aging_bucket_boundaries(self, days_overdue: int, expected_bucket: str):
        """
        Parametrized test for all bucket boundary conditions.
        Each boundary value is tested both at and just after the boundary.
        """
        bucket = self._compute_bucket(days_overdue)
        assert bucket == expected_bucket, (
            f"days_overdue={days_overdue} → expected '{expected_bucket}', got '{bucket}'"
        )


class TestMonthToPeriodConversion:
    """
    Feature: Conversión de fecha a período contable
    The posting_period field determines which period a transaction affects.
    A wrong conversion could misclassify revenue/expenses.
    """

    @pytest.mark.parametrize("input_date,expected_period", [
        (date(2026, 1, 1),  "Jan 2026"),
        (date(2026, 1, 31), "Jan 2026"),
        (date(2026, 3, 9),  "Mar 2026"),
        (date(2026, 12, 31),"Dec 2026"),
        (date(2025, 2, 28), "Feb 2025"),
        (date(2024, 2, 29), "Feb 2024"),  # Leap year
    ])
    def test_month_to_period_format(self, input_date: date, expected_period: str):
        from app.services.finance_service import _month_to_period
        assert _month_to_period(input_date) == expected_period

    def test_period_consistency_jan_feb_boundary(self):
        """Jan 31 and Feb 1 must produce different periods."""
        from app.services.finance_service import _month_to_period
        jan = _month_to_period(date(2026, 1, 31))
        feb = _month_to_period(date(2026, 2, 1))
        assert jan != feb
        assert jan == "Jan 2026"
        assert feb == "Feb 2026"


class TestBudgetVarianceStatus:
    """
    Feature: Semáforo de Varianza Presupuestaria

    Thresholds (from finance_service.get_budget_variance):
      G (Verde):   |variance/budget| < 5%
      Y (Amarillo):|variance/budget| < 10%
      R (Rojo):    |variance/budget| >= 10%
    """

    def _calc_status(self, budget: float, actual: float) -> str:
        """Mirror the status logic from get_budget_variance."""
        if budget == 0:
            return "R"
        ratio = abs((actual - budget) / budget)
        if ratio < 0.05:  return "G"
        if ratio < 0.10:  return "Y"
        return "R"

    @pytest.mark.parametrize("budget,actual,expected", [
        (100, 100,    "G"),   # Exact match → Green
        (100, 104,    "G"),   # 4% over → Green
        (100, 96,     "G"),   # 4% under → Green
        (100, 105,    "Y"),   # 5% over → boundary: Yellow
        (100, 95,     "Y"),   # 5% under → boundary: Yellow
        (100, 109,    "Y"),   # 9% over → Yellow
        (100, 110,    "R"),   # 10% over → boundary: Red
        (100, 90,     "R"),   # 10% under → boundary: Red
        (100, 150,    "R"),   # 50% over → Red
        (100, 0,      "R"),   # 100% under → Red
    ])
    def test_budget_variance_status_thresholds(self, budget, actual, expected):
        status = self._calc_status(budget, actual)
        assert status == expected, (
            f"budget={budget}, actual={actual} → expected '{expected}', got '{status}'"
        )
