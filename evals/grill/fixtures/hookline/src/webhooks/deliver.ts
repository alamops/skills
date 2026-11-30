import { request } from 'undici';
import { db, deliveries } from '../db';
import { sign } from './sign';

// One attempt, 5s timeout. A failure is logged and the delivery marked failed.
export async function deliver(sub: { id: string; url: string; secret: string }, event: { id: string; type: string; body: unknown }) {
  const payload = JSON.stringify(event.body);
  try {
    const res = await request(sub.url, {
      method: 'POST', body: payload, headersTimeout: 5000,
      headers: { 'content-type': 'application/json', 'x-hookline-signature': sign(sub.secret, payload), 'x-hookline-event': event.type },
    });
    const ok = res.statusCode >= 200 && res.statusCode < 300;
    await db.insert(deliveries).values({ subscriptionId: sub.id, eventId: event.id, status: ok ? 'sent' : 'failed', httpStatus: res.statusCode });
  } catch (e) {
    await db.insert(deliveries).values({ subscriptionId: sub.id, eventId: event.id, status: 'failed', error: String(e) });
  }
}
