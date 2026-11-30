-- Dashboard usage totals per billing period
SELECT customer_id, currency, SUM(amount_cents)
FROM invoices
JOIN customers USING (customer_id)
WHERE period = $1
GROUP BY customer_id, currency;
