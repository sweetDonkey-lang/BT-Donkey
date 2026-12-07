-- Budget tracker core schema (Postgres / Supabase)
-- Amounts are stored in integer cents (EUR unless currency says otherwise) to avoid float rounding.

create extension if not exists "pgcrypto";

-- Budget categories, optionally nested (e.g. Food > Groceries)
create table categories (
  id            uuid primary key default gen_random_uuid(),
  name          text not null unique,
  parent_id     uuid references categories(id) on delete set null,
  monthly_budget_cents integer,           -- null = no budget set
  color         text,
  created_at    timestamptz not null default now()
);

-- Bank / money accounts (N26, Wise balances, cash)
create table accounts (
  id            uuid primary key default gen_random_uuid(),
  provider      text not null check (provider in ('n26', 'wise', 'cash', 'other')),
  name          text not null,
  currency      char(3) not null default 'EUR',
  external_id   text,                      -- id at the provider
  unique (provider, external_id)
);

-- Transactions pulled from banks (or entered manually)
create table transactions (
  id              uuid primary key default gen_random_uuid(),
  account_id      uuid not null references accounts(id) on delete cascade,
  external_id     text,                    -- provider transaction id, used for idempotent syncs
  booked_at       date not null,
  amount_cents    integer not null,        -- negative = money out
  currency        char(3) not null default 'EUR',
  amount_eur_cents integer,                -- converted for reporting (Wise multi-currency)
  counterparty    text,
  description     text,
  category_id     uuid references categories(id),  -- used when there is no itemised receipt
  raw             jsonb,                   -- original payload for debugging
  created_at      timestamptz not null default now(),
  unique (account_id, external_id)
);

-- A photographed receipt
create table receipts (
  id              uuid primary key default gen_random_uuid(),
  status          text not null default 'pending'
                  check (status in ('pending', 'extracted', 'reviewed', 'failed')),
  image_path      text not null,           -- Supabase Storage path
  source          text not null default 'app' check (source in ('app', 'telegram', 'email')),
  merchant        text,
  merchant_address text,
  purchased_at    timestamptz,
  total_cents     integer,
  currency        char(3) default 'EUR',
  payment_method  text,                    -- e.g. 'card', 'cash'
  vat_breakdown   jsonb,                   -- [{rate: 7, net_cents, vat_cents, gross_cents}]
  transaction_id  uuid references transactions(id) on delete set null,  -- matched bank transaction
  extraction      jsonb,                   -- full model output, kept for evals/debugging
  model           text,
  confidence      numeric(3,2),
  error           text,
  created_at      timestamptz not null default now()
);

-- Individual line items on a receipt; each one can go to its own category
create table receipt_items (
  id               uuid primary key default gen_random_uuid(),
  receipt_id       uuid not null references receipts(id) on delete cascade,
  position         integer not null,
  raw_text         text not null,          -- as printed, e.g. 'BIO VOLLM. 1,5%'
  name             text,                   -- normalised, e.g. 'Organic whole milk 1.5%'
  quantity         numeric(10,3) default 1,
  unit_price_cents integer,
  total_cents      integer not null,       -- negative for discounts and Pfand returns
  vat_rate         numeric(4,1),           -- 7.0 or 19.0 in Germany
  item_type        text not null default 'product'
                   check (item_type in ('product', 'deposit', 'deposit_return', 'discount', 'fee')),
  category_id      uuid references categories(id),
  suggested_category_id uuid references categories(id),  -- what the AI proposed
  category_source  text check (category_source in ('ai', 'rule', 'user')),
  unique (receipt_id, position)
);

-- Learned rules: when the user corrects an item, remember it for next time
create table category_rules (
  id            uuid primary key default gen_random_uuid(),
  pattern       text not null,             -- normalised item text or merchant
  scope         text not null check (scope in ('item', 'merchant')),
  category_id   uuid not null references categories(id) on delete cascade,
  hits          integer not null default 0,
  unique (pattern, scope)
);

create index on transactions (booked_at);
create index on receipts (purchased_at);
create index on receipt_items (category_id);

-- Spending per category per month, combining itemised receipts and un-itemised transactions
create view monthly_spend as
with receipt_lines as (
  select date_trunc('month', r.purchased_at)::date as month,
         i.category_id,
         i.total_cents
  from receipt_items i
  join receipts r on r.id = i.receipt_id
  where r.status in ('extracted', 'reviewed')
),
bank_lines as (
  -- transactions not already explained by a receipt
  select date_trunc('month', t.booked_at)::date as month,
         t.category_id,
         -coalesce(t.amount_eur_cents, t.amount_cents) as total_cents
  from transactions t
  where t.amount_cents < 0
    and not exists (select 1 from receipts r where r.transaction_id = t.id)
)
select month, category_id, sum(total_cents) as spent_cents
from (select * from receipt_lines union all select * from bank_lines) x
group by month, category_id;

-- Starter categories tuned for life in Berlin
insert into categories (name) values
  ('Groceries'), ('Drugstore & household'), ('Eating out'), ('Coffee & snacks'),
  ('Transport'), ('Rent & utilities'), ('Internet & phone'), ('Health'),
  ('Clothing'), ('Entertainment'), ('Travel'), ('Subscriptions'),
  ('Admin & fees'), ('Gifts'), ('Other');
