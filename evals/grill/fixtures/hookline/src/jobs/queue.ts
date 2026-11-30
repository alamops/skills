import { Queue, Worker } from 'bullmq';
export const events = new Queue('events', { connection: { host: process.env.REDIS_HOST } });
// BullMQ supports per-job attempts + backoff ({ attempts, backoff: { type: 'exponential', delay } }); unused today.
export function startWorker(handler: (job: any) => Promise<void>) {
  return new Worker('events', handler, { connection: { host: process.env.REDIS_HOST }, concurrency: 20 });
}
