export type Role = 'billing_admin' | 'finance' | 'viewer';
export const canViewInvoices = (r: Role) => r === 'billing_admin' || r === 'finance' || r === 'viewer';
export const canIssueRefunds = (r: Role) => r === 'billing_admin';
