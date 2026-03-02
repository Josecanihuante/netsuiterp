// ── Auth ────────────────────────────────────────────────────────────────────
export type Role = "owner" | "admin" | "accountant" | "analyst" | "viewer";

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: Role;
  is_active: boolean;
  tenant_id: string;
}

// ── Account ─────────────────────────────────────────────────────────────────
export type AccountType =
  | "Bank" | "AccountsReceivable" | "OtherCurrentAsset" | "FixedAsset"
  | "AccountsPayable" | "OtherCurrentLiability" | "Equity"
  | "Income" | "Expense" | "CostOfGoodsSold";

export interface Account {
  id: string;
  external_id: string | null;
  number: string;
  name: string;
  account_type: AccountType;
  currency: string;
  is_active: boolean;
  created_at: string;
}

// ── Journal ──────────────────────────────────────────────────────────────────
export interface JournalLine {
  id: string;
  account_id: string;
  debit: number;
  credit: number;
  memo: string | null;
}

export interface JournalEntry {
  id: string;
  external_id: string | null;
  entry_date: string;
  posting_period: string;
  memo: string;
  status: string;
  source_module: string;
  lines: JournalLine[];
  created_at: string;
}

// ── Customer ─────────────────────────────────────────────────────────────────
export interface Customer {
  id: string;
  external_id: string | null;
  company_name: string;
  tax_id: string | null;
  segment: string;
  email: string | null;
  city: string | null;
  country: string;
  currency: string;
  credit_limit: number | null;
  is_active: boolean;
  created_at: string;
}

// ── Invoice ──────────────────────────────────────────────────────────────────
export interface Invoice {
  id: string;
  external_id: string | null;
  invoice_number: string;
  issue_date: string;
  due_date: string | null;
  posting_period: string;
  product: string | null;
  quantity: number | null;
  subtotal: number;
  tax_amount: number;
  total: number;
  currency: string;
  status: string;
  customer_id: string;
  created_at: string;
}

// ── BSC ──────────────────────────────────────────────────────────────────────
export type Perspective = "Financiera" | "Clientes" | "Procesos" | "Aprendizaje";
export type TrafficLight = "G" | "Y" | "R";

export interface BscIndicator {
  id: string;
  code: string;
  name: string;
  perspective: Perspective;
  unit: string | null;
  target_value: number | null;
  objective: string | null;
  is_active: boolean;
}

export interface BscMeasurement {
  id: string;
  indicator_id: string;
  measurement_date: string;
  actual_value: number;
  target_value: number | null;
  traffic_light: TrafficLight | null;
  notes: string | null;
}

// ── Budget ───────────────────────────────────────────────────────────────────
export interface Budget {
  id: string;
  period_start: string;
  amount: number;
  actual_amount: number | null;
  budget_type: string;
  currency: string;
}

// ── Paginated ─────────────────────────────────────────────────────────────────
export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

// ── Import ───────────────────────────────────────────────────────────────────
export interface ImportJob {
  id: string;
  module: string;
  filename: string;
  status: string;
  total_rows: number;
  processed_rows: number;
  error_rows: number;
  errors: Array<{ row: string | number; error: string }> | null;
  created_at: string;
  completed_at: string | null;
}
