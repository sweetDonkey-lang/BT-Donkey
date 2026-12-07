-- The web app signs in with Supabase Auth (email magic link) and uses the public anon key.
-- Row level security lets only signed-in users read and change data; n8n uses the service role key.

alter table categories     enable row level security;
alter table accounts       enable row level security;
alter table transactions   enable row level security;
alter table receipts       enable row level security;
alter table receipt_items  enable row level security;
alter table category_rules enable row level security;

create policy "signed-in read"  on categories     for select to authenticated using (true);
create policy "signed-in read"  on accounts       for select to authenticated using (true);
create policy "signed-in read"  on transactions   for select to authenticated using (true);
create policy "signed-in read"  on receipts       for select to authenticated using (true);
create policy "signed-in read"  on receipt_items  for select to authenticated using (true);
create policy "signed-in read"  on category_rules for select to authenticated using (true);

create policy "signed-in edit"  on receipt_items  for update to authenticated using (true) with check (true);
create policy "signed-in edit"  on receipts       for update to authenticated using (true) with check (true);
create policy "signed-in edit"  on transactions   for update to authenticated using (true) with check (true);

-- Recording a correction: set the item's category and learn a rule for next time, in one call.
create or replace function recategorise_item(item_id uuid, new_category uuid)
returns void language plpgsql security invoker as $$
declare
  item_text text;
begin
  update receipt_items
     set category_id = new_category, category_source = 'user'
   where id = item_id
  returning lower(coalesce(raw_text, name)) into item_text;

  insert into category_rules (pattern, scope, category_id, hits)
  values (item_text, 'item', new_category, 1)
  on conflict (pattern, scope)
  do update set category_id = excluded.category_id, hits = category_rules.hits + 1;
end $$;

create policy "signed-in learn" on category_rules for insert to authenticated with check (true);
create policy "signed-in learn update" on category_rules for update to authenticated using (true) with check (true);
grant execute on function recategorise_item(uuid, uuid) to authenticated;

-- Views bypass row level security unless they run as the caller
alter view monthly_spend set (security_invoker = on);
grant select on monthly_spend to authenticated;
