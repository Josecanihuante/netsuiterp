"""
test_double_entry.py — Unit tests for the double-entry accounting invariant.

This is the most critical invariant in the Finance module.
A violation would produce phantom money — catastrophic business impact.

Coverage: _validate_double_entry() in finance_service.py
Risk level: CRITICAL — P0
"""
import pytest
from decimal import Decimal
from fastapi import HTTPException

from app.services.finance_service import _validate_double_entry


class TestDoubleEntryValidation:
    """
    Test the fundamental double-entry accounting invariant:
    sum(debit) MUST equal sum(credit), and neither can be zero.
    """

    # ── Happy Path ──────────────────────────────────────────────────────────

    def test_balanced_two_lines(self):
        """Simple two-line balanced entry should pass validation."""
        lines = [
            {"debit": 1_000_000, "credit": 0},
            {"debit": 0,         "credit": 1_000_000},
        ]
        # Should not raise
        _validate_double_entry(lines)

    def test_balanced_multi_line(self):
        """Multi-line entry with multiple debits and credits — still balanced."""
        lines = [
            {"debit": 600_000, "credit": 0},
            {"debit": 400_000, "credit": 0},
            {"debit": 0,       "credit": 1_000_000},
        ]
        _validate_double_entry(lines)

    def test_decimal_precision_balanced(self):
        """Decimal cent-precision entries must still balance correctly."""
        lines = [
            {"debit": "1190000.19", "credit": "0"},
            {"debit": "0",           "credit": "1000000.00"},
            {"debit": "0",           "credit": "190000.19"},
        ]
        _validate_double_entry(lines)

    def test_large_amounts_balanced(self):
        """Multi-billion entries should validate without float overflow issues."""
        lines = [
            {"debit": "9999999999.99", "credit": "0"},
            {"debit": "0",             "credit": "9999999999.99"},
        ]
        _validate_double_entry(lines)

    # ── Sad Path ──────────────────────────────────────────────────────────

    def test_unbalanced_debit_greater(self):
        """Debit > Credit must raise HTTPException 422."""
        lines = [
            {"debit": 1_000_000, "credit": 0},
            {"debit": 0,         "credit": 900_000},  # Off by 100K
        ]
        with pytest.raises(HTTPException) as exc_info:
            _validate_double_entry(lines)
        assert exc_info.value.status_code == 422
        assert "no cuadra" in exc_info.value.detail.lower()
        assert "1000000" in exc_info.value.detail

    def test_unbalanced_credit_greater(self):
        """Credit > Debit must raise HTTPException 422."""
        lines = [
            {"debit": 100,   "credit": 0},
            {"debit": 0,     "credit": 500},
        ]
        with pytest.raises(HTTPException) as exc_info:
            _validate_double_entry(lines)
        assert exc_info.value.status_code == 422

    def test_all_zeros_raises(self):
        """All-zero entry is meaningless — must raise 422."""
        lines = [
            {"debit": 0, "credit": 0},
            {"debit": 0, "credit": 0},
        ]
        with pytest.raises(HTTPException) as exc_info:
            _validate_double_entry(lines)
        assert exc_info.value.status_code == 422
        assert "0" in exc_info.value.detail

    def test_missing_debit_key_defaults_to_zero(self):
        """Lines with missing 'debit' key should default to 0."""
        lines = [
            {"credit": 0},           # No 'debit' key → 0
            {"credit": 500},         # Will cause imbalance
        ]
        # total_debit = 0, total_credit = 500 → unbalanced, but not zero debit
        # Should raise for imbalance
        with pytest.raises(HTTPException) as exc_info:
            _validate_double_entry(lines)
        assert exc_info.value.status_code == 422

    def test_single_line_unbalanced(self):
        """A single-line entry cannot be balanced (debit ≠ credit)."""
        lines = [{"debit": 1_000, "credit": 0}]
        with pytest.raises(HTTPException) as exc_info:
            _validate_double_entry(lines)
        assert exc_info.value.status_code == 422

    def test_empty_lines_raises(self):
        """An empty lines list should raise (total = 0 = zero entry)."""
        with pytest.raises(HTTPException) as exc_info:
            _validate_double_entry([])
        assert exc_info.value.status_code == 422

    # ── Edge Cases ────────────────────────────────────────────────────────

    def test_floating_point_trap(self):
        """
        Classic float trap: 0.1 + 0.2 ≠ 0.3 in float arithmetic.
        The service uses Decimal — this must work without precision loss.
        """
        lines = [
            {"debit": "0.10", "credit": "0"},
            {"debit": "0.20", "credit": "0"},
            {"debit": "0",    "credit": "0.30"},
        ]
        # Would fail with float: 0.1 + 0.2 = 0.30000000000000004
        # Should pass with Decimal
        _validate_double_entry(lines)

    def test_debit_and_credit_on_same_line_balanced(self):
        """
        Edge case: a line with both debit and credit amounts.
        Should be counted correctly in totals.
        """
        lines = [
            {"debit": 1000, "credit": 200},    # net +800 debit
            {"debit": 200,  "credit": 1000},   # net +800 credit
        ]
        # total_debit = 1200, total_credit = 1200 → balanced
        _validate_double_entry(lines)

    @pytest.mark.parametrize("amount", [
        Decimal("0.01"),    # 1 cent
        Decimal("0.001"),   # sub-cent (should still work)
        Decimal("1"),
        Decimal("999999999"),
    ])
    def test_parametrized_balanced_amounts(self, amount):
        """Various amounts that balance should all pass."""
        lines = [
            {"debit": str(amount), "credit": "0"},
            {"debit": "0",         "credit": str(amount)},
        ]
        _validate_double_entry(lines)
