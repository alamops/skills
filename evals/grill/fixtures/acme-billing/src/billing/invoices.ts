import { db } from '../db';
import type { Ctx } from '../ctx';

// All tenant-owned reads go through here: it pins tenant_id from the session, never from input.
export function scopedQuery(ctx: Ctx, sql: string, params: unknown[] = []) {
  return db.query(`WITH scoped AS (SELECT * FROM invoices WHERE tenant_id = $1) ${sql}`, [ctx.tenantId, ...params]);
}

export type InvoiceStatus = 'draft' | 'open' | 'paid' | 'void' | 'uncollectible';

export async function listInvoices(ctx: Ctx, from: string, to: string) {
  return scopedQuery(ctx, 'SELECT * FROM scoped WHERE issued_at >= $2 AND issued_at < $3 ORDER BY issued_at', [from, to]);
}
