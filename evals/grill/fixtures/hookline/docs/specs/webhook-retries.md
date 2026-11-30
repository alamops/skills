# Webhook retries

Customers tell us they miss webhooks when their endpoint is briefly down (deploys, restarts). Today we try once and give up.

- Retry failed deliveries.
- Customers should be able to see each delivery's attempts in the dashboard.
- Don't hammer customer endpoints.
- Should work with our existing queue.
