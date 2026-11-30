export type AuditEvent = 'invoice.viewed' | 'statement.downloaded' | 'usage.exported';
export async function audit(ctx: { tenantId: string; userId: string }, event: AuditEvent, data: Record<string, unknown>) {
  /* inserts into audit_log */
}
