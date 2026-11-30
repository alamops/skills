import { db } from '../db';
export async function listCustomers(tenantId: string) {
  return db.query('SELECT * FROM customers WHERE tenant_id = $1 AND deleted_at IS NULL ORDER BY name', [tenantId]);
}
