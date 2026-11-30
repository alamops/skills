import { createHmac } from 'node:crypto';
export const sign = (secret: string, body: string) => createHmac('sha256', secret).update(body).digest('hex');
