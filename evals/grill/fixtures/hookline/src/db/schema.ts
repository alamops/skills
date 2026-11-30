import { pgTable, text, integer, timestamp } from 'drizzle-orm/pg-core';
export const deliveries = pgTable('deliveries', {
  id: text('id').primaryKey(), subscriptionId: text('subscription_id').notNull(), eventId: text('event_id').notNull(),
  status: text('status').notNull(), // 'sent' | 'failed'
  httpStatus: integer('http_status'), error: text('error'), createdAt: timestamp('created_at').defaultNow(),
});
export const subscriptions = pgTable('subscriptions', {
  id: text('id').primaryKey(), tenantId: text('tenant_id').notNull(), url: text('url').notNull(), secret: text('secret').notNull(),
  enabled: integer('enabled').notNull().default(1),
});
