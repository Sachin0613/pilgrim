# ReconcileIQ — Build Log

Engineering diary for Pilgrim Intern Challenge Track 02. Written as the work
happened; every number here was produced by actually running the code.

## 1. Problem statement

Orders, two gateways, COD couriers and a bank statement never agree at month
end. Finance needs to prove every order was paid, every rupee reached the bank
and every refund reached the customer — continuously, not in a spreadsheet
panic on the 1st.

## 2. Architecture (as built)

- **Frontend**: Next.js 16 (App Router), TypeScript, Tailwind CSS 4, Recharts,
  lucide-react. Six pages: Overview, Import Centre, Reconcile, Exceptions,
  Webhooks, Reports. Dark-navy sidebar (`#0F172A`), indigo primary (`#4F46E5`).
- **Backend**: FastAPI + SQLAlchemy 2 + Pydantic v2. 21 endpoints under
  `/api/v1`. Swagger at `/docs`.
- **Database**: Supabase PostgreSQL (project `reconcileiq`, region ap-south-1),
  13 tables applied through a tracked migration (`create_finance_tables`).
  Connected through the Supabase IPv4 pooler (`postgres.<ref>@…:6543`).
- **Integration**: the challenge's `webhook_emitter.py` replays signed events
  to `POST /api/v1/webhooks/payments` (HMAC-SHA256 over the raw body).
- **Tests**: 47 pytest cases — engine rules, real-data regression, financial
  equation, webhook security/idempotency, API workflows.

## 3. Data flow

```
CSV files → import (SHA-256 dedupe, natural-key upsert) → Postgres
   → canonical records → pure rule engine → exceptions + summary
   → fingerprint-persisted rows → dashboard / reports / exceptions.csv
```

## 4. Key engineering decisions

### Integer paise everywhere
`₹999.99 → 99999`. Rupee columns are parsed once through `Decimal` at the CSV
edge; the engine only ever sees ints. No float ever touches a balance.

### The as-of date is derived, not hardcoded
`derive_as_of()` = max(bank date, settlement date, remittance date) = 2026-12-09
for this pack. The reviewers will hand over a *different month* in the
interview — the engine carries zero November-2026 assumptions (no hardcoded
order ids, amounts, counts or calendar dates).

### Evidence-based "received"
The razorpay payments export starts at 2026-10-31 23:35 UTC (≈05:05 IST on
1 Nov). Twenty-two prepaid orders placed between 00:01–05:06 IST on 1 Nov have
no row in the payments CSV — a naive engine flags them all as
`MISSING_PAYMENT`. Their captures **are** present in settlement batch
`setl_aWJLfFqJzcsm` (settled 3 Nov), matched to the orders by exact amount +
gateway multiset. Settlement is proof of receipt, so these are *not*
exceptions. The only genuinely unpayable "paid" orders are the 5 whose sole
gateway attempt failed → `PAID_BUT_FAILED`.

### Signed explained line (no double counting)
- Duplicate charge that was refunded: net correct → **not** flagged.
- Duplicate charge never refunded: flagged once, with a **negative** cash
  impact (excess money arrived) so `expected = received + transit + fees +
  explained` still ties out.
- A missing settlement, a missing bank credit and a missing COD remittance for
  the *same* underlying order would double-count — the engine flags each
  problem at exactly one stage: payment → settlement → bank → courier.

### Webhook safety
- Signature computed over the **raw bytes** received (never a re-serialised
  JSON), compared with `hmac.compare_digest`.
- Duplicate `X-Event-Id` → 200 acknowledged, zero state change.
- State machine: `captured` is never downgraded by a late `payment.failed`;
  `refund.processed` is terminal — a late `refund.failed` cannot undo it.
- Invalid signature → 401, the event is not even stored as processed.

### Exception fingerprints
`sha256(issue_type|order_id|payment_id|amount)` with a partial unique index on
open rows. Re-runs refresh `run_id`, never duplicate rows, and reopen a
resolved issue only if it recurs.

## 5. Business rules implemented (from the pack)

| Rule | Source |
|---|---|
| Captured/FAILED payment states per gateway, exact paise/rupee columns | data README |
| Store `financial_status` is a *belief*, not evidence | brief |
| Settlement net = Σ(amount − fee − tax); refunds & adjustments negative | data README |
| Bank NEFT narrations carry the batch UTR; IMPS carries the COD ref | data README |
| Couriers remit within **10 days of delivery** | data README |
| Open + lost disputes are deducted from settlements; won are not | data README |
| Files run up to **9 Dec 2026** → derived as-of | data README |
| Expected = received + in transit + explained | brief |

## 6. Edge cases covered (tests)

Exact/missing/partial/aggregate payments · failed→success sequence ·
duplicate vs split payments · refunded duplicates · settlement evidence ·
zero-value replacement orders · negative-amount rejection · COD short /
overdue / within-window · batch matched / short / excess / missing / not-yet-due
· unsettled overdue vs in-transit · orphans · failed refunds · late webhook
ordering (capture wins, processed refund wins) · duplicate deliveries ·
forged signatures · CSV column/format contract · full equation tie-out ·
real-data count regression (57 = expected).

## 7. Assumptions (ambiguity → decision taken)

1. **`webhook_events.jsonl` was not in the uploaded pack** — the emitter script
   was. The endpoint is implemented and exercised with the same signing scheme
   (verified against `webhook_emitter.py` source); replay the real file once
   available: `python3 data/webhook_emitter.py --url … --secret …`.
2. As-of = max(bank, settlement, remittance date) = 9 Dec 2026 (pack states
   files run up to that date).
3. `COD_MISSING_REMITTANCE` amount = order total (courier collected on
   delivery; `cod_collected` equals `total` for every remitted row, so this
   generalises).
4. `SETTLEMENT_MISSING` fires after 3 days without a batch (gateways settle
   T+1/T+2 per the brief).
5. The 4 refunded duplicate charges are considered resolved (net = order
   value) and are not listed as open exceptions.
6. Disputes opened after the as-of date (2 rows in the pack, dated 19/22 Dec)
   are out of scope for a 9 Dec reconciliation — not deducted, not flagged.
7. `payment_id` column carries the identifier that best explains the problem
   (refund's payment id for `REFUND_FAILED`, settlement id for bank issues,
   AWB for COD, per the brief's own example rows).

## 8. AI usage

- AI-assisted development throughout (code drafting, data analysis scripts,
  test design). All AI-produced logic was validated by executing it against
  the real dataset and by hand-derived cross-checks (e.g. the multiset proof
  that the 22 boundary orders exactly consume the 22 settlement-only payments).
- Corrections made during the build (real, not invented):
  - a COD order initially consumed a boundary-order settlement match
    (pool keyed by amount only) → fixed by keying on amount **and** gateway and
    restricting to prepaid orders;
  - `MISSING_PAYMENT` initially fired for one boundary order → caught by the
    real-data count regression test;
  - in-transit COD was double-counted for orders already remitted inside the
    window → equation surfaced it as −₹1,89,222.30 unexplained; fixed by
    excluding remitted orders from the in-transit line;
  - `now()` server defaults broke SQLite tests → portable `CURRENT_TIMESTAMP`.

## 9. Testing

```bash
cd backend && python3 -m pytest -v
# 47 passed
```

Suites: `test_reconciliation.py` (pure rules), `test_pipeline_real_data.py`
(regression: 57 exceptions, exact per-type counts, equation = ₹0 unexplained,
repo `output/exceptions.csv` byte-identical to a fresh run),
`test_webhooks.py` (security + idempotency + ordering), `test_api.py`
(health, CSV contract, investigation workflow).

## 10. What didn't work / known limitations

- **Supabase direct host is IPv6-only from this sandbox** — used the IPv4
  transaction pooler instead (works from Render too; `NullPool` configured).
- **`webhook_events.jsonl` missing from the pack** (see assumption 1).
- Notifications (Discord/Resend) were planned but the actual brief does not
  require them; the required third-party HTTP interaction — signed webhooks
  from their emitter — is implemented and tested instead.
- No authentication layer yet (single finance-user demo). Supabase Auth is
  wired for later via `SUPABASE_URL` env placeholder.
- Exception *amounts* are the rupees at stake per the brief; the equation uses
  separately-computed signed impacts (they differ by design for excess-cash
  issues such as orphans and duplicates).

## 11. Running costs

₹0 — Supabase free tier (Mumbai), Vercel free tier, Render free tier, GitHub.
No paid APIs used.

## 12. Future improvements

- Background reconciliation worker (Celery/ARQ) instead of synchronous runs.
- Supabase Auth + role-based access for finance vs auditor.
- Settlement ageing curves and a courier scorecard.
- Webhook replay UI (re-drive failed events from the monitor page).

## 13. Deployment (2026-12-20)

- **API → Vercel**: project `reconcileiq-api`, FastAPI framework preset,
  entrypoint `app` in `app/main.py`; secrets `DATABASE_URL` (Supabase pooler,
  port 6543, `prepare_threshold=None` for psycopg3) + `WEBHOOK_SECRET`.
  Live at https://reconcileiq-api-eight.vercel.app — verified: health ok,
  ready database connected, summary as_of 2026-12-09 open 57 balanced
  unexplained 0, exceptions.csv 58 lines with the exact required header.
- **Frontend → Vercel**: project `reconcileiq-web`. Two hard platform
  constraints shaped the recipe:
  1. Any strict-JSON object sent as `files[].data` is coerced to an object and
     rejected (`data should be string`) — so `package.json` / `tsconfig.json`
     can never ride the upload API (BOM workaround also fails: Turbopack
     rejects BOM'd package.json with `expected value at line 1 column 1`).
  2. `framework: nextjs` fatally requires `next` in the uploaded package.json
     manifest (`NEXT_NO_VERSION`). Probe proof: an installCommand that writes a
     correct package.json (`NEXT=16.5.3` read back from disk) still fails —
     detection reads the uploaded manifest, not the build directory.
  Working recipe: deployment `project_settings.framework = "vite"` (enum-valid,
  no fatal detection), `installCommand = "true"`, `buildCommand` decodes
  `PKG_JSON_B64` + `TS_JSON_B64` env vars → `npm install` → `next build`,
  `outputDirectory = "out"` with `output: "export"` + `trailingSlash: true`
  (flat `route.html` 404s under Vercel static serving; `route/index.html`
  works). Tailwind v4 only compiles when `turbopack.rules["*.css"].loaders =
  ["@tailwindcss/turbopack"]` is present — otherwise the export ships ~4KB of
  unstyled CSS (caught by grepping utilities out of the export).
  `NEXT_PUBLIC_API_BASE` bakes the API origin into the client bundle;
  rewrites are incompatible with static export and FastAPI CORS is `*`.
  Live at https://reconcileiq-mu.vercel.app — all six routes return 200 with
  styles and the baked API host confirmed in the deployed chunks.
- Team aliases (`*-sachins-projects-4dc3a9c0.vercel.app`) sit behind Vercel
  SSO (`ssoProtection: all_except_custom_domains`); only the auto custom
  domains above are publicly openable without login.
