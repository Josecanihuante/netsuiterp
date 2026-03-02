"""
NexusERP Import Service
Handles Excel/CSV parsing and bulk data loading with validation,
audit trail and rollback on error.
"""
from __future__ import annotations
import uuid
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import List, Dict, Any, Tuple
import io

import openpyxl
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text

from app.models import (
    Account, Customer, Invoice, JournalEntry, JournalLine,
    BscIndicator, BscMeasurement, Budget, ImportJob, AuditLog
)


class ImportError(Exception):
    def __init__(self, errors: List[Dict]):
        self.errors = errors
        super().__init__(f"{len(errors)} errores en importación")


class ImportService:
    def __init__(self, db: AsyncSession, tenant_id: uuid.UUID, user_id: uuid.UUID):
        self.db = db
        self.tenant_id = tenant_id
        self.user_id = user_id

    async def process_file(
        self, filename: str, file_bytes: bytes, module: str, sheet_name: str | None = None
    ) -> ImportJob:
        """Main entry point. Parses file and dispatches to module handler."""
        job = ImportJob(
            id=uuid.uuid4(),
            tenant_id=self.tenant_id,
            created_by=self.user_id,
            module=module,
            filename=filename,
            status="running",
        )
        self.db.add(job)
        await self.db.flush()

        try:
            rows = self._parse_file(file_bytes, filename, sheet_name)
            job.total_rows = len(rows)

            handlers = {
                "accounts": self._import_accounts,
                "customers": self._import_customers,
                "invoices": self._import_invoices,
                "journals": self._import_journals,
                "bsc": self._import_bsc,
                "budget": self._import_budget,
            }
            handler = handlers.get(module)
            if not handler:
                raise ValueError(f"Módulo no soportado: {module}")

            processed, errors = await handler(rows)
            job.processed_rows = processed
            job.error_rows = len(errors)
            job.errors = errors
            job.status = "done" if not errors else "done_with_errors"
            job.completed_at = datetime.utcnow()

            await self._audit("IMPORT", module, str(job.id), {
                "module": module, "filename": filename,
                "total": job.total_rows, "processed": processed, "errors": len(errors)
            })
            await self.db.commit()

        except Exception as e:
            await self.db.rollback()
            job.status = "error"
            job.errors = [{"row": 0, "error": str(e)}]
            self.db.add(job)
            await self.db.commit()
            raise

        return job

    def _parse_file(self, file_bytes: bytes, filename: str, sheet_name: str | None) -> List[Dict]:
        """Parse Excel or CSV and return list of dicts."""
        if filename.lower().endswith(".csv"):
            import csv
            content = file_bytes.decode("utf-8-sig")
            reader = csv.DictReader(io.StringIO(content))
            return [row for row in reader]

        wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True)
        ws = wb[sheet_name] if sheet_name and sheet_name in wb.sheetnames else wb.active
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            return []
        headers = [str(h).strip() if h is not None else f"col_{i}" for i, h in enumerate(rows[0])]
        return [
            {headers[i]: cell for i, cell in enumerate(row)}
            for row in rows[1:]
            if any(c is not None for c in row)
        ]

    # ── Account Import ────────────────────────────────────────────────────────
    async def _import_accounts(self, rows: List[Dict]) -> Tuple[int, List]:
        errors = []
        processed = 0
        NS_TYPE_MAP = {
            "bank": "Bank", "accountsreceivable": "AccountsReceivable",
            "othercurrentasset": "OtherCurrentAsset", "fixedasset": "FixedAsset",
            "accountspayable": "AccountsPayable", "othercurrentliability": "OtherCurrentLiability",
            "equity": "Equity", "income": "Income", "expense": "Expense",
            "costofgoodssold": "CostOfGoodsSold",
        }
        for i, row in enumerate(rows, 2):
            try:
                number = str(row.get("Account Number") or row.get("Codigo") or "").strip()
                name = str(row.get("Account Name") or row.get("Nombre Cuenta") or "").strip()
                acc_type = str(row.get("Account Type") or row.get("Tipo") or "Expense").strip()
                acc_type = NS_TYPE_MAP.get(acc_type.lower(), acc_type)
                external_id = str(row.get("External ID") or f"ACC-{number}").strip()

                if not number or not name:
                    errors.append({"row": i, "error": "Número y nombre son requeridos"})
                    continue

                # Upsert by number
                result = await self.db.execute(
                    select(Account).where(Account.tenant_id == self.tenant_id, Account.number == number)
                )
                account = result.scalar_one_or_none()
                if account:
                    account.name = name
                    account.account_type = acc_type
                else:
                    account = Account(
                        id=uuid.uuid4(), tenant_id=self.tenant_id,
                        external_id=external_id, number=number,
                        name=name, account_type=acc_type,
                    )
                    self.db.add(account)
                processed += 1
            except Exception as e:
                errors.append({"row": i, "error": str(e)})

        return processed, errors

    # ── Customer Import ───────────────────────────────────────────────────────
    async def _import_customers(self, rows: List[Dict]) -> Tuple[int, List]:
        errors = []
        processed = 0
        for i, row in enumerate(rows, 2):
            try:
                ext_id = str(row.get("External ID") or row.get("Customer_ID") or "").strip()
                name = str(row.get("Company Name") or row.get("Nombre") or "").strip()
                tax_id = str(row.get("Tax ID") or row.get("RUT") or "").strip()

                if not ext_id or not name:
                    errors.append({"row": i, "error": "ID y nombre son requeridos"})
                    continue

                result = await self.db.execute(
                    select(Customer).where(Customer.tenant_id == self.tenant_id, Customer.external_id == ext_id)
                )
                customer = result.scalar_one_or_none()
                data = {
                    "company_name": name, "tax_id": tax_id or None,
                    "city": str(row.get("City") or row.get("Ciudad") or "").strip() or None,
                    "country": str(row.get("Country") or row.get("Pais") or "CL").strip()[:3],
                    "currency": str(row.get("Currency") or row.get("Moneda") or "CLP").strip(),
                    "payment_terms": str(row.get("Terms") or row.get("Condicion_Pago") or "").strip() or None,
                }
                if customer:
                    for k, v in data.items():
                        setattr(customer, k, v)
                else:
                    customer = Customer(id=uuid.uuid4(), tenant_id=self.tenant_id, external_id=ext_id, **data)
                    self.db.add(customer)
                processed += 1
            except Exception as e:
                errors.append({"row": i, "error": str(e)})

        return processed, errors

    # ── Invoice Import ────────────────────────────────────────────────────────
    async def _import_invoices(self, rows: List[Dict]) -> Tuple[int, List]:
        errors = []
        processed = 0
        # Cache customers by external_id
        cust_result = await self.db.execute(
            select(Customer.id, Customer.external_id).where(Customer.tenant_id == self.tenant_id)
        )
        cust_map = {row.external_id: row.id for row in cust_result}

        for i, row in enumerate(rows, 2):
            try:
                ext_id = str(row.get("External ID") or row.get("Invoice_Number") or "").strip()
                cust_ext = str(row.get("Customer") or row.get("Customer_ID") or "").strip()
                cust_id = cust_map.get(cust_ext)
                if not cust_id:
                    errors.append({"row": i, "error": f"Cliente '{cust_ext}' no encontrado"})
                    continue

                issue_date = self._parse_date(row.get("Date") or row.get("Fecha_Emision"))
                subtotal = Decimal(str(row.get("Amount") or row.get("Subtotal") or "0"))
                tax = Decimal(str(row.get("Tax Amount") or row.get("IVA_19%") or "0"))
                total = Decimal(str(row.get("Total") or subtotal + tax))

                result = await self.db.execute(
                    select(Invoice).where(Invoice.tenant_id == self.tenant_id, Invoice.external_id == ext_id)
                )
                invoice = result.scalar_one_or_none()
                if not invoice:
                    invoice = Invoice(
                        id=uuid.uuid4(), tenant_id=self.tenant_id,
                        external_id=ext_id, invoice_number=ext_id,
                        customer_id=cust_id, issue_date=issue_date,
                        posting_period=issue_date.strftime("%b %Y"),
                        product=str(row.get("Item") or row.get("Producto") or ""),
                        quantity=int(row.get("Quantity") or row.get("Cantidad") or 0) or None,
                        unit_price=Decimal(str(row.get("Rate") or row.get("Precio_Unitario") or "0")) or None,
                        subtotal=subtotal, tax_amount=tax, total=total,
                        currency=str(row.get("Currency") or "CLP"),
                    )
                    self.db.add(invoice)
                processed += 1
            except Exception as e:
                errors.append({"row": i, "error": str(e)})

        return processed, errors

    # ── Journal Import ────────────────────────────────────────────────────────
    async def _import_journals(self, rows: List[Dict]) -> Tuple[int, List]:
        errors = []
        processed = 0
        # Cache accounts by number
        acc_result = await self.db.execute(
            select(Account.id, Account.number).where(Account.tenant_id == self.tenant_id)
        )
        acc_map = {row.number: row.id for row in acc_result}

        # Group by External ID
        groups: Dict[str, List[Dict]] = {}
        for row in rows:
            ext_id = str(row.get("External ID") or row.get("Journal_ID") or "").strip()
            groups.setdefault(ext_id, []).append(row)

        for ext_id, lines in groups.items():
            try:
                first = lines[0]
                entry_date = self._parse_date(first.get("Date") or first.get("Fecha"))
                memo = str(first.get("Memo") or first.get("Referencia") or "")
                period = str(first.get("Posting Period") or entry_date.strftime("%b %Y"))

                entry = JournalEntry(
                    id=uuid.uuid4(), tenant_id=self.tenant_id,
                    external_id=ext_id, entry_date=entry_date,
                    posting_period=period, memo=memo, status="posted",
                )
                self.db.add(entry)

                total_d = Decimal("0")
                total_c = Decimal("0")
                for row in lines:
                    acct_raw = str(row.get("Account") or row.get("Cuenta") or "").strip()
                    acct_num = acct_raw.split()[0] if acct_raw else ""
                    acct_id = acc_map.get(acct_num)
                    if not acct_id:
                        raise ValueError(f"Cuenta '{acct_raw}' no encontrada")

                    debit = Decimal(str(row.get("Debit") or row.get("Debito") or "0"))
                    credit = Decimal(str(row.get("Credit") or row.get("Credito") or "0"))
                    total_d += debit
                    total_c += credit
                    line = JournalLine(
                        id=uuid.uuid4(), tenant_id=self.tenant_id,
                        entry_id=entry.id, account_id=acct_id,
                        debit=debit, credit=credit,
                        memo=str(row.get("Line Memo") or memo),
                    )
                    self.db.add(line)

                if abs(total_d - total_c) > Decimal("0.01"):
                    raise ValueError(f"Asiento {ext_id} descuadrado: Debe={total_d} ≠ Haber={total_c}")

                processed += len(lines)
            except Exception as e:
                errors.append({"row": ext_id, "error": str(e)})

        return processed, errors

    # ── BSC Import ────────────────────────────────────────────────────────────
    async def _import_bsc(self, rows: List[Dict]) -> Tuple[int, List]:
        errors = []
        processed = 0
        for i, row in enumerate(rows, 2):
            try:
                name = str(row.get("Indicador") or row.get("Name") or "").strip()
                perspective = str(row.get("Perspectiva") or row.get("Perspective") or "Financiera").strip()
                result_val = str(row.get("Resultado") or row.get("Actual") or "0").replace("%","").strip()
                target_val = str(row.get("Meta") or row.get("Target") or "0").replace("%","").strip()
                semaforo = str(row.get("Semaforo") or row.get("TrafficLight") or "Y").strip()[0].upper()

                if not name:
                    errors.append({"row": i, "error": "Nombre del indicador requerido"})
                    continue

                # Find or create indicator
                res = await self.db.execute(
                    select(BscIndicator).where(BscIndicator.tenant_id == self.tenant_id, BscIndicator.name == name)
                )
                indicator = res.scalar_one_or_none()
                if not indicator:
                    indicator = BscIndicator(
                        id=uuid.uuid4(), tenant_id=self.tenant_id,
                        code=name[:30], name=name, perspective=perspective,
                        target_value=Decimal(target_val) if target_val else None,
                    )
                    self.db.add(indicator)
                    await self.db.flush()

                measurement = BscMeasurement(
                    id=uuid.uuid4(), tenant_id=self.tenant_id,
                    indicator_id=indicator.id,
                    measurement_date=date.today(),
                    actual_value=Decimal(result_val) if result_val else Decimal("0"),
                    target_value=Decimal(target_val) if target_val else None,
                    traffic_light=semaforo if semaforo in ("G","Y","R") else "Y",
                )
                self.db.add(measurement)
                processed += 1
            except Exception as e:
                errors.append({"row": i, "error": str(e)})

        return processed, errors

    # ── Budget Import ─────────────────────────────────────────────────────────
    async def _import_budget(self, rows: List[Dict]) -> Tuple[int, List]:
        errors = []
        processed = 0
        meses_map = {"ene":1,"feb":2,"mar":3,"abr":4,"may":5,"jun":6,"jul":7,"ago":8,"sep":9,"oct":10,"nov":11,"dic":12}
        for i, row in enumerate(rows, 2):
            try:
                mes = str(row.get("Mes") or "").lower().strip()
                ppto = Decimal(str(row.get("Ventas_Presupuesto") or row.get("Amount") or "0"))
                real = row.get("Ventas_Real") or row.get("Actual")

                month_num = meses_map.get(mes[:3], None)
                if not month_num:
                    errors.append({"row": i, "error": f"Mes inválido: '{mes}'"})
                    continue

                period_start = date(2025, month_num, 1)
                res = await self.db.execute(
                    select(Budget).where(
                        Budget.tenant_id == self.tenant_id,
                        Budget.period_start == period_start,
                        Budget.budget_type == "ORIGINAL",
                    )
                )
                budget = res.scalar_one_or_none()
                if budget:
                    budget.amount = ppto
                    if real is not None:
                        budget.actual_amount = Decimal(str(real))
                else:
                    budget = Budget(
                        id=uuid.uuid4(), tenant_id=self.tenant_id,
                        period_start=period_start, amount=ppto,
                        actual_amount=Decimal(str(real)) if real is not None else None,
                        budget_type="ORIGINAL", currency="CLP",
                    )
                    self.db.add(budget)
                processed += 1
            except Exception as e:
                errors.append({"row": i, "error": str(e)})

        return processed, errors

    # ── Helpers ───────────────────────────────────────────────────────────────
    def _parse_date(self, val: Any) -> date:
        if isinstance(val, (date, datetime)):
            return val.date() if isinstance(val, datetime) else val
        if val is None:
            raise ValueError("Fecha requerida")
        s = str(val).strip()
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d-%m-%Y"):
            try:
                return datetime.strptime(s, fmt).date()
            except ValueError:
                continue
        raise ValueError(f"Formato de fecha inválido: '{s}'")

    async def _audit(self, action: str, resource_type: str, resource_id: str, after_data: dict):
        log = AuditLog(
            id=uuid.uuid4(),
            tenant_id=self.tenant_id,
            user_id=self.user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            after_data=after_data,
        )
        self.db.add(log)
