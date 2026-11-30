CREATE TABLE invoices (
  invoice_id uuid PRIMARY KEY, tenant_id uuid NOT NULL, customer_id uuid NOT NULL,
  number text NOT NULL, status text NOT NULL, issued_at timestamptz, amount_cents bigint NOT NULL,
  currency char(3) NOT NULL, tax_cents bigint NOT NULL DEFAULT 0, paid_at timestamptz, notes text
);
CREATE TABLE customers (customer_id uuid PRIMARY KEY, tenant_id uuid NOT NULL, name text NOT NULL, po_number text, deleted_at timestamptz);
