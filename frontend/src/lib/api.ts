// API client — always same-origin; Next rewrites proxy to FastAPI.
/** Absolute API origin baked in at build from NEXT_PUBLIC_API_BASE ("" = same origin). */
export const API_BASE = process.env.NEXT_PUBLIC_API_BASE || "";

export const api = {
  async get<T>(path: string): Promise<T> {
    const res = await fetch(API_BASE + path, { cache: "no-store" });
    if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
    return res.json();
  },
  async send<T>(path: string, method: string, body?: unknown): Promise<T> {
    const res = await fetch(API_BASE + path, {
      method,
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
      cache: "no-store",
    });
    if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
    return res.json();
  },
};

export type DashboardSummary = {
  run_id: string;
  as_of: string;
  completed_at: string | null;
  open_exceptions: number;
  exceptions_by_type: Record<string, number>;
  exceptions_by_status: Record<string, number>;
  import_batches: number;
  webhook_events: number;
  webhooks_processed: number;
  summary: {
    expected_paise: number;
    received_paise: number;
    in_transit_paise: number;
    fees_paise: number;
    explained_paise: number;
    unexplained_paise: number;
    balanced: boolean;
    counts: Record<string, number>;
    totals: Record<string, number>;
    order_value_paise: number;
    cod_collected_paise: number;
    processed_refunds_paise: number;
    dispute_deductions_paise: number;
    bank_credits_paise: number;
    cod_received_paise: number;
  };
};

export type ExceptionItem = {
  id: string;
  issue_type: string;
  order_id: string;
  payment_id: string;
  amount: string;
  amount_paise: number;
  explanation: string;
  status: string;
  created_at: string;
  resolved_at: string | null;
  notes?: { id: string; author: string; note: string; created_at: string }[];
};

/** Exact rupees from integer paise. */
export function rs(paise: number): string {
  const neg = paise < 0;
  const v = Math.abs(paise);
  const s = (v / 100).toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  return `${neg ? "−" : ""}₹${s}`;
}

/** Compact rupees for KPI cards: ₹54.47 L / ₹1.2 Cr */
export function rsCompact(paise: number): string {
  const rupees = paise / 100;
  const abs = Math.abs(rupees);
  if (abs >= 1e7) return `₹${(rupees / 1e7).toFixed(2)} Cr`;
  if (abs >= 1e5) return `₹${(rupees / 1e5).toFixed(2)} L`;
  return rs(paise);
}

export const ISSUE_META: Record<string, { label: string; color: string; bg: string }> = {
  PAID_BUT_FAILED: { label: "Paid, payment failed", color: "#DC2626", bg: "#FEE2E2" },
  MISSING_PAYMENT: { label: "Missing payment", color: "#DC2626", bg: "#FEE2E2" },
  DUPLICATE_PAYMENT: { label: "Duplicate charge", color: "#DC2626", bg: "#FEE2E2" },
  PAYMENT_AMOUNT_MISMATCH: { label: "Amount mismatch", color: "#D97706", bg: "#FEF3C7" },
  REFUND_FAILED: { label: "Refund failed", color: "#D97706", bg: "#FEF3C7" },
  SETTLEMENT_MISSING: { label: "Settlement missing", color: "#DC2626", bg: "#FEE2E2" },
  BANK_CREDIT_MISSING: { label: "Bank credit missing", color: "#DC2626", bg: "#FEE2E2" },
  BANK_CREDIT_SHORT: { label: "Bank credit short", color: "#DC2626", bg: "#FEE2E2" },
  BANK_CREDIT_EXCESS: { label: "Bank credit excess", color: "#D97706", bg: "#FEF3C7" },
  COD_SHORT_REMITTANCE: { label: "COD short remitted", color: "#D97706", bg: "#FEF3C7" },
  COD_MISSING_REMITTANCE: { label: "COD not remitted", color: "#DC2626", bg: "#FEE2E2" },
  ORPHAN_PAYMENT: { label: "Orphan payment", color: "#7C3AED", bg: "#EDE9FE" },
};
