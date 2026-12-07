-- Newer Supabase projects no longer give the API roles access to new tables automatically.
-- Without these grants n8n gets "permission denied for table ..." even with the secret key.
-- Row level security (002_app_access.sql) still decides what signed-in users can see and change.

grant usage on schema public to service_role, authenticated;

-- n8n (secret / service_role key): full access
grant all on all tables    in schema public to service_role;
grant all on all sequences in schema public to service_role;
grant execute on all functions in schema public to service_role;

-- Web app (signed-in users): access is limited by the row level security policies
grant select, insert, update on all tables in schema public to authenticated;
grant usage, select on all sequences in schema public to authenticated;
