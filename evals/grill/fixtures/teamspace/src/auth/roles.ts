export type TeamRole = 'owner' | 'admin' | 'member';
export const canManageMembers = (r: TeamRole) => r === 'owner' || r === 'admin';
