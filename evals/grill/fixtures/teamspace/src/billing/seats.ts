import { prisma } from '../db';
export async function seatsAvailable(teamId: string) {
  const team = await prisma.team.findUniqueOrThrow({ where: { id: teamId }, include: { _count: { select: { memberships: true } } } });
  return team._count.memberships < team.seatLimit;
}
