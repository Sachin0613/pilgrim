# ReconcileIQ — Payment Reconciliation & Financial Operations

> Every order. Every payment. Every rupee accounted for.

A full-stack reconciliation platform for an e-commerce finance team: it ingests
store orders, two payment gateways' transactions, refunds, chargebacks,
settlement batches, courier COD remittances and the company's bank statement,
then deterministically finds **every exception** and proves the money ties out
to the rupee.

Built for **Pilgrim Intern Challenge — Track 02: Payment Reconciliation**.

---

## The financial equation

The whole product is organised around one identity, checked on every run:

```
expected = received + in transit + gateway fees + explained exceptions
```

For the supplied November 2026 dataset (as of 9 Dec 2026):

| Component | Amount |
|---|---:|
| Expected (money that should convert to cash) | ₹54,47,108.12 |
| Received (actual bank credits) | ₹50,84,720.13 |
| In transit (COD inside the 10-day window) | ₹1,85,327.35 |
| Gateway fees & GST (all settlement batches) | ₹85,685.56 |
| Explained exceptions (signed, from identified issues) | ₹91,375.08 |
| **Unexplained difference** | **₹0.00** ✓ |

Every component is computed **independently from evidence** — the explained
line is built from the exceptions the engine identified, never as a plug figure.

---

## `output/exceptions.csv` — 57 exceptions found

Exactly the five required columns:
`issue_type,order_id,payment_id,amount,explanation`

| issue_type | Count | Amount | What it means |
|---|---:|---:|---|
| `ORPHAN_PAYMENT` | 15 | ₹11,684.00 | Captured money whose order doesn't exist in the store export |
| `COD_MISSING_REMITTANCE` | 10 | ₹10,131.55 | Delivered COD orders past the 10-day remittance window with no remittance row |
| `PAID_BUT_FAILED` | 5 | ₹4,109.85 | Store says paid, gateway only has a failed attempt |
| `PAYMENT_AMOUNT_MISMATCH` | 5 | ₹650.00 | Captured less than the order value |
| `COD_SHORT_REMITTANCE` | 5 | ₹550.00 | Courier remitted less than it collected |
| `DUPLICATE_PAYMENT` | 4 | ₹6,262.60 | Charged twice, extra charge never refunded |
| `REFUND_FAILED` | 4 | ₹2,693.70 | Gateway reports the customer refund failed |
| `SETTLEMENT_MISSING` | 7 | ₹6,518.85 | Captured payments that never appear in any settlement batch |
| `BANK_CREDIT_MISSING` | 1 | ₹79,720.43 | A settled batch (UTR) with no matching bank credit |
| `BANK_CREDIT_SHORT` | 1 | ₹250.00 | Bank credited less than the settlement net |

Regenerate at any time:

```bash
python3 scripts/generate_exceptions.py     # writes output/exceptions.csv
```

### Deliberate non-findings (avoiding false positives)

- **22 early-morning Nov-1 orders** have no row in `razorpay_payments.csv`
  (the export starts ~05:05 IST) but their captures **are in the 3 Nov
  settlement batch** — settlement is evidence of receipt, so they are *not*
  flagged as missing payments.
- **4 of the 8 duplicate charges were fully refunded** — the net position is
  correct, so only the 4 unrefunded duplicates are exceptions.
- **Won disputes** and **disputes opened after the as-of date** are not
  deducted and not flagged.
- **Failed refunds** are a customer liability, not a bank shortfall — they are
  flagged, but carry ₹0 cash impact in the equation.
- **COD orders still inside the 10-day courier window** are in transit, not
  exceptions.

---

## Architecture

```
┌──────────────────────┐    /api/* proxy     ┌────────────────────────┐
│  Next.js 16 frontend │ ──────────────────► │  FastAPI backend       │
│  Tailwind · Recharts │   next.config.ts    │  Python 3.13           │
│  6 pages, dark-navy  │                     │  SQLAlchemy 2          │
└──────────────────────┘                     └───────────┬────────────┘
                                                        │
        POST /api/v1/webhooks/payments                  │
        HMAC-SHA256(raw body) = X-Signature             ▼
┌──────────────────────┐                     ┌────────────────────────┐
│  webhook_emitter.py  │ ──────────────────► │  Supabase PostgreSQL   │
│  (challenge pack)    │   signed + retried  │  13 tables · Mumbai    │
└──────────────────────┘                     └────────────────────────┘
```

- **Engine** (`backend/app/services/reconciliation.py`) is pure and
  deterministic — no I/O, no database, integer paise everywhere.
- **As-of date is derived from the data** (max date across bank / settlement /
  remittance files) — nothing about November 2026 is hardcoded, so a different
  month of files runs unchanged.
- **Webhooks**: signature over the *raw request body*, dedup by `X-Event-Id`,
  captured states are never downgraded by late `payment.failed`, and
  `refund.processed` is terminal. Invalid signature → 401 with zero state change.

## Repository layout

```
reconcileiq/
├── backend/            FastAPI app (api/, services/, models/, tests/)
├── frontend/           Next.js 16 app (6 pages, Tailwind, Recharts)
├── data/               Challenge dataset (9 CSVs + brief + emitter)
├── output/             exceptions.csv — the required deliverable
├── scripts/            generate_exceptions.py
├── docs/               architecture notes
├── README.md
├── BUILD_LOG.md        engineering diary — decisions, trade-offs, limits
└── render.yaml         backend deployment descriptor
```

## Run locally

```bash
# 1. Backend (needs DATABASE_URL — see backend/.env.example)
cd backend
pip install -r requirements.txt
python -m uvicorn app.main:app --port 8000

# 2. Import the challenge data + run a reconciliation
curl -X POST localhost:8000/api/v1/imports/seed
curl -X POST localhost:8000/api/v1/reconciliation/run

# 3. Frontend
cd ../frontend
npm install
npm run dev            # http://localhost:3000  (proxies /api → :8000)
```

### Test the webhook endpoint like the reviewers will

```bash
python3 data/webhook_emitter.py \
  --url http://localhost:8000/api/v1/webhooks/payments \
  --secret <your WEBHOOK_SECRET>
```

### Tests

```bash
cd backend && python3 -m pytest -v      # 47 tests
```

## API

Interactive docs at `GET /docs` (Swagger UI). Highlights:

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/v1/dashboard/summary` | Financial KPIs + balanced flag |
| POST | `/api/v1/reconciliation/run` | Execute the engine, persist exceptions |
| GET | `/api/v1/exceptions?status=&issue_type=&q=` | Filterable exception list |
| POST | `/api/v1/exceptions/{id}/notes` / `/resolve` | Investigation workflow |
| GET | `/api/v1/reports/exceptions.csv` | The required output file |
| POST | `/api/v1/webhooks/payments` | Signed, idempotent webhook receiver |
| GET | `/api/v1/webhooks/events` | Live event monitor |

## Deployment

Both apps are live on Vercel (Hobby plan), database on Supabase:

- **Frontend**: **https://reconcileiq-mu.vercel.app** — Next.js 16 static
  export (`output: "export"` + `trailingSlash`). The API origin is baked into
  the bundle at build time via `NEXT_PUBLIC_API_BASE`; there are no rewrites.
- **API**: **https://reconcileiq-api-eight.vercel.app** — FastAPI on Vercel
  (Python 3.12). Health `/api/v1/health`, OpenAPI `/docs`, CSV exports under
  `/api/v1/reports/*.csv`.
- **Database**: Supabase PostgreSQL (Mumbai, ap-south-1) — schema applied via
  migration `create_finance_tables`; `DATABASE_URL` stored as a Vercel secret
  (pooler port 6543).

Smoke test:

```bash
curl -s https://reconcileiq-api-eight.vercel.app/api/v1/dashboard/summary
curl -s https://reconcileiq-api-eight.vercel.app/api/v1/reports/exceptions.csv | head -3
```

Note: team-scoped Vercel aliases (`*-sachins-projects-4dc3a9c0.vercel.app`)
require Vercel SSO; the two custom domains above are the public entry points.
`render.yaml` remains as an alternative backend target.

## Key engineering decisions

1. **Integer paise, never floats** — all money is `int` minor units; rupee
   strings convert through `Decimal` exactly once at the CSV edge.
2. **Deterministic rules, not AI** — financial classification must be
   explainable and reproducible; every exception carries a plain-English sentence.
3. **Evidence-based receipts** — a payment counts as received only with
   evidence (capture row *or* settlement batch). Settlement evidence closes the
   month-boundary export gap instead of raising false `MISSING_PAYMENT`s.
4. **Signed explained line** — excess cash (duplicates, settled orphans)
   appears as a *negative* explained amount so the equation stays honest.
5. **Fingerprint-deduplicated exceptions** — re-running reconciliation never
   duplicates open issues; resolved issues reopen only if they recur.

See `BUILD_LOG.md` for the full engineering diary.
