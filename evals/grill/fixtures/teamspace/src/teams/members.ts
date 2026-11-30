import { prisma } from '../db';
import { seatsAvailable } from '../billing/seats';
export async function addMember(teamId: string, userId: string, role: 'admin' | 'member') {
  if (!(await seatsAvailable(teamId))) throw new Error('SEAT_LIMIT');
  return prisma.membership.create({ data: { teamId, userId, role } });
}
export async function removeMember(teamId: string, userId: string) {
  return prisma.membership.delete({ where: { teamId_userId: { teamId, userId } } });
}
