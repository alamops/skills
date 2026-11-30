import type { FastifyInstance } from 'fastify';
import { canViewInvoices } from '../auth/roles';
import { listInvoices } from './invoices';
export async function invoiceRoutes(app: FastifyInstance) {
  app.get('/invoices', async (req) => {
    if (!canViewInvoices(req.user.role)) throw app.httpErrors.forbidden();
    return listInvoices(req.ctx, req.query.from, req.query.to);
  });
}
