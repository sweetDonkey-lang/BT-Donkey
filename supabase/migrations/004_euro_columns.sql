-- Readable euro columns alongside the integer-cent columns (computed automatically).
alter table receipt_items
  add column total_eur numeric(10,2) generated always as (total_cents / 100.0) stored,
  add column unit_price_eur numeric(10,2) generated always as (unit_price_cents / 100.0) stored;
alter table receipts
  add column total_eur numeric(10,2) generated always as (total_cents / 100.0) stored;
