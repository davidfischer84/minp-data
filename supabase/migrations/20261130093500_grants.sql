-- Nya Supabase-projekt ger inga tabellrättigheter automatiskt. RLS-reglerna avgör sedan vilka rader som syns.
grant usage on schema public to anon, authenticated;
grant select, update on public.households to authenticated;
grant select, update on public.members to authenticated;
grant select, insert, update, delete on public.profiles, public.vehicles, public.sessions, public.streets,
  public.push_subs, public.reminders to authenticated;
