# ReconcileIQ — Architecture

## Components

| Layer | Technology | Notes |
|---|---|---|
| UI | Next.js 16 + Tailwind 4 + Recharts | six pages, same-origin `/api/*` |
| Proxy | Next `rewrites()` → FastAPI | browser never sees another origin |
| API | FastAPI, 21 endpoints, Swagger `/docs` | thin routes over services |
| Engine | pure Python, no I/O | integer paise, deterministic rules |
| DB | Supabase PostgreSQL (ap-south-1) | 13 tables, migration-tracked |
| Webhooks | HMAC-SHA256 over raw body | idempotent, order-independent |

## Reconciliation stages

1. **Order ↔ payment** — captures + settlement evidence vs order total.
2. **Refunds** — failed refunds are customer-facing exceptions.
3. **COD** — 10-day remittance window from `delivered_at`; short remittances.
4. **Settlement ↔ bank** — batch net (amount − fee − tax) vs NEFT credit by UTR.
5. **Unsettled captures** — captured but never batched, after T+3.
6. **Orphans** — captured payments with no store order.

## Equation

`expected = received + in transit + gateway fees + explained exceptions`

- `expected`: prepaid order totals + COD collected − processed refunds
  + duplicate-charge reversals − in-window dispute deductions
- `received`: all settlement NEFT credits + all COD IMPS credits
- `in transit`: COD delivered but not yet due (and not yet remitted)
- `gateway fees`: fee + GST across **all** settlement batches
- `explained`: signed cash impact of every identified exception
  (positive = shortfall, negative = excess cash)

Unexplained for Nov 2026 = ₹0.00.

## Webhook state rules

| Event | Effect |
|---|---|
| `payment.captured` | insert or upgrade to captured (terminal) |
| `payment.failed` | insert only if absent; never downgrades a capture |
| `refund.processed` | insert or set processed (terminal) |
| `refund.failed` | insert if absent; cannot override processed |
| duplicate `X-Event-Id` | 200, no state change |
| bad signature | 401, no state change |
