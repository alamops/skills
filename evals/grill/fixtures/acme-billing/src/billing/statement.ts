import { tenantTimezone } from '../tenants';
// Monthly statement: month boundaries are computed in the tenant's configured time zone.
export async function monthRange(tenantId: string, year: number, month: number) {
  const tz = await tenantTimezone(tenantId);
  return { from: zonedStartOfMonth(year, month, tz), to: zonedStartOfMonth(year, month + 1, tz) };
}
declare function zonedStartOfMonth(y: number, m: number, tz: string): string;
