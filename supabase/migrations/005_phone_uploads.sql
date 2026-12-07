-- Phone uploads: the web app puts the photo straight into Storage and adds a 'pending' receipt.
-- n8n (on any machine, even one the phone can't reach) picks pending receipts up on a schedule.

-- 1. A 'processing' state so two n8n runs never read the same receipt twice.
alter table receipts drop constraint if exists receipts_status_check;
alter table receipts add constraint receipts_status_check
  check (status in ('pending', 'processing', 'extracted', 'reviewed', 'failed'));
alter table receipts add column if not exists updated_at timestamptz not null default now();

create or replace function touch_updated_at() returns trigger language plpgsql as $$
begin new.updated_at = now(); return new; end $$;
drop trigger if exists receipts_touch on receipts;
create trigger receipts_touch before update on receipts
  for each row execute function touch_updated_at();

create index if not exists receipts_status_idx on receipts (status, created_at);

-- 2. Signed-in users may add a receipt (only as a new, unread upload) and delete their receipts.
drop policy if exists "signed-in upload" on receipts;
create policy "signed-in upload" on receipts for insert to authenticated
  with check (status = 'pending' and source = 'app');
drop policy if exists "signed-in delete" on receipts;
create policy "signed-in delete" on receipts for delete to authenticated using (true);
grant delete on receipts to authenticated;

-- 3. Storage: signed-in users may upload, view and delete photos in the private 'receipts' bucket.
drop policy if exists "signed-in upload photos" on storage.objects;
create policy "signed-in upload photos" on storage.objects for insert to authenticated
  with check (bucket_id = 'receipts');
drop policy if exists "signed-in view photos" on storage.objects;
create policy "signed-in view photos" on storage.objects for select to authenticated
  using (bucket_id = 'receipts');
drop policy if exists "signed-in delete photos" on storage.objects;
create policy "signed-in delete photos" on storage.objects for delete to authenticated
  using (bucket_id = 'receipts');

-- 4. n8n claims one receipt at a time. SKIP LOCKED means overlapping runs never grab the same one.
--    A receipt stuck in 'processing' (n8n crashed, laptop asleep) is retried after 10 minutes,
--    up to 3 tries, then marked failed so the app can offer "Try again".
alter table receipts add column if not exists attempts integer not null default 0;

create or replace function claim_next_receipt() returns setof receipts
language plpgsql as $$
begin
  update receipts set status = 'failed', error = 'Could not be read after 3 tries'
   where status = 'processing' and attempts >= 3 and updated_at < now() - interval '10 minutes';

  return query
  update receipts set status = 'processing', attempts = attempts + 1, error = null
   where id = (select id from receipts
                where status = 'pending'
                   or (status = 'processing' and attempts < 3 and updated_at < now() - interval '10 minutes')
                order by created_at
                limit 1
                for update skip locked)
  returning *;
end $$;

revoke execute on function claim_next_receipt() from public, anon, authenticated;
grant execute on function claim_next_receipt() to service_role;
