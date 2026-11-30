# Invoice CSV export (BILL-412)

Finance wants to download invoices for a date range as a CSV to import into their accounting tool.

## Decisions already made (finance + eng sync, Nov 12)
- **Where:** an "Export CSV" button on the invoices page, next to the date-range picker.
- **Columns:** invoice number, issue date, customer name, amount, currency (always), plus tax amount and payment status/date. No PO number, no internal notes.
- **Date range:** inclusive start date, exclusive end date, evaluated in the **tenant's time zone** (same as the monthly statement).
- **Deleted customers:** their invoices **are included**, with a `customer_status` column reading `deleted`, so totals match the usage dashboard.
- **Size limit:** at most **100,000 rows** per export. Above that, refuse with: "This range has more than 100,000 invoices. Pick a shorter date range and export again."
- **File:** `invoices-<tenant-slug>-<from>-to-<to>.csv`, UTF-8 with BOM, comma-separated, amounts as decimals with a dot.
- **Audit:** each export writes an audit event with the range and the row count.

## Acceptance
- A finance user can export March and import the file into the accounting tool without edits.
- Totals in the file match the usage dashboard for the same period.

## Not decided yet
- Nothing flagged — "should be straightforward".
