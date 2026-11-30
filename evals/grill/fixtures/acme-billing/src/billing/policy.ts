import type { Role } from '../auth/roles';
// Internal notes can hold staff-only comments.
export const canSeeNotes = (role: Role) => role === 'billing_admin';
