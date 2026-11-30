-- Realtidsstatus för laddpunkter (NOBIL Real-time via Enova). Öppen att läsa för alla.
create table if not exists public.charger_status (
  evse_uid text primary key,
  nobil_id text not null,
  status text not null,
  updated_at timestamptz not null default now()
);
create index if not exists charger_status_nobil on public.charger_status (nobil_id);
alter table public.charger_status enable row level security;
create policy "alla kan läsa laddstatus" on public.charger_status for select to anon, authenticated using (true);
grant select on public.charger_status to anon, authenticated;

create or replace function private.nobil_tick() returns void
language plpgsql security definer set search_path = '' as $$
begin
  perform net.http_post(
    url := 'https://jubapugnyuapceyqmhik.supabase.co/functions/v1/nobil-rt',
    headers := jsonb_build_object('Content-Type', 'application/json',
      'x-cron', (select v from private.app_keys where k = 'cron')),
    body := '{}'::jsonb
  );
end $$;

select cron.unschedule(jobid) from cron.job where jobname = 'minp-nobil';
select cron.schedule('minp-nobil', '* * * * *', 'select private.nobil_tick()');
