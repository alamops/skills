# Project rules
- Every tenant-owned read goes through `scopedQuery()` in `src/billing/invoices.ts`. Never query tenant tables directly.
- Money is integer cents (`amount_cents`) plus an ISO currency code. Never floats.
- Bulk reads write an audit event (`src/audit/events.ts`).
- Roles: `billing_admin`, `finance`, `viewer` (see `src/auth/roles.ts`).
