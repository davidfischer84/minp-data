-- Min P: konton, familj, fordon, parkeringar, Mina gator och pushpåminnelser.
-- Allt skyddas med radnivåsäkerhet (RLS): man ser bara sitt eget och sin familjs.

create extension if not exists pg_cron with schema pg_catalog;
create extension if not exists pg_net with schema extensions;

-- Privata nycklar (VAPID för push, hemlighet för schemalagda anrop). Nås aldrig från appen.
create schema if not exists private;
revoke all on schema private from public, anon, authenticated;
create table if not exists private.app_keys (k text primary key, v text not null);
revoke all on private.app_keys from public, anon, authenticated;
insert into private.app_keys (k, v)
values ('cron', replace(gen_random_uuid()::text || gen_random_uuid()::text, '-', ''))
on conflict (k) do nothing;

-- ---------- Tabeller ----------
create table public.profiles (
  id uuid primary key references auth.users on delete cascade,
  name text,
  welcomed_at timestamptz,
  created_at timestamptz not null default now()
);

create table public.households (
  id uuid primary key default gen_random_uuid(),
  name text not null default 'Min familj',
  created_by uuid references auth.users on delete set null,
  created_at timestamptz not null default now()
);

create table public.members (
  household_id uuid not null references public.households on delete cascade,
  user_id uuid not null references auth.users on delete cascade,
  role text not null default 'member' check (role in ('owner', 'member')),
  name text,
  joined_at timestamptz not null default now(),
  primary key (household_id, user_id)
);
create index on public.members (user_id);

create table public.invites (
  code text primary key,
  household_id uuid not null references public.households on delete cascade,
  created_by uuid references auth.users on delete cascade,
  expires_at timestamptz not null default now() + interval '7 days'
);

create table public.vehicles (
  id uuid primary key default gen_random_uuid(),
  household_id uuid not null references public.households on delete cascade,
  reg text not null check (length(reg) between 2 and 10),
  name text,
  created_at timestamptz not null default now(),
  unique (household_id, reg)
);

-- Parkeringar. Förberett för betalning senare (pris, status).
create table public.sessions (
  id uuid primary key default gen_random_uuid(),
  household_id uuid not null references public.households on delete cascade,
  user_id uuid references auth.users on delete set null,
  device_key text,
  vehicle_reg text,
  kom text,
  place text,
  lat double precision,
  lng double precision,
  kind text,
  started_at timestamptz not null,
  ends_at timestamptz,
  ended_at timestamptz,
  est_cost numeric,
  pay_status text not null default 'none',
  created_at timestamptz not null default now(),
  unique (household_id, device_key)
);
create index on public.sessions (household_id, started_at desc);

create table public.streets (
  household_id uuid not null references public.households on delete cascade,
  key text not null,
  data jsonb not null,
  updated_at timestamptz not null default now(),
  primary key (household_id, key)
);

create table public.push_subs (
  endpoint text primary key,
  user_id uuid not null references auth.users on delete cascade,
  p256dh text not null,
  auth text not null,
  ua text,
  created_at timestamptz not null default now()
);
create index on public.push_subs (user_id);

create table public.reminders (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users on delete cascade,
  key text not null default 'park',
  due_at timestamptz not null,
  title text not null,
  body text,
  url text,
  sent_at timestamptz,
  created_at timestamptz not null default now()
);
create index on public.reminders (due_at) where sent_at is null;
create index on public.reminders (user_id, key);

-- ---------- Hjälpfunktioner ----------
create or replace function public.my_households() returns setof uuid
language sql stable security definer set search_path = '' as $$
  select household_id from public.members where user_id = auth.uid()
$$;
revoke all on function public.my_households() from public, anon;
grant execute on function public.my_households() to authenticated;

create or replace function public.is_email_user() returns boolean
language sql stable as $$
  select auth.uid() is not null and not coalesce((auth.jwt() ->> 'is_anonymous')::boolean, false)
$$;

-- ---------- Radnivåsäkerhet ----------
alter table public.profiles enable row level security;
alter table public.households enable row level security;
alter table public.members enable row level security;
alter table public.invites enable row level security;
alter table public.vehicles enable row level security;
alter table public.sessions enable row level security;
alter table public.streets enable row level security;
alter table public.push_subs enable row level security;
alter table public.reminders enable row level security;

create policy "egen profil" on public.profiles for all to authenticated
  using (id = auth.uid()) with check (id = auth.uid());

create policy "familjen syns" on public.households for select to authenticated
  using (id in (select public.my_households()));
create policy "familjen kan byta namn" on public.households for update to authenticated
  using (id in (select public.my_households())) with check (id in (select public.my_households()));

create policy "familjemedlemmar syns" on public.members for select to authenticated
  using (household_id in (select public.my_households()));
create policy "eget namn i familjen" on public.members for update to authenticated
  using (user_id = auth.uid()) with check (user_id = auth.uid());

create policy "familjens bilar" on public.vehicles for all to authenticated
  using (household_id in (select public.my_households()))
  with check (household_id in (select public.my_households()));

create policy "familjens parkeringar" on public.sessions for all to authenticated
  using (household_id in (select public.my_households()))
  with check (household_id in (select public.my_households()));

create policy "familjens gator" on public.streets for all to authenticated
  using (household_id in (select public.my_households()))
  with check (household_id in (select public.my_households()));

create policy "egna pushprenumerationer" on public.push_subs for all to authenticated
  using (user_id = auth.uid()) with check (user_id = auth.uid());

create policy "egna påminnelser" on public.reminders for all to authenticated
  using (user_id = auth.uid()) with check (user_id = auth.uid());

-- invites: inga direkta rättigheter, bara via funktionerna nedan.

-- ---------- Funktioner som appen anropar ----------

-- Publik VAPID-nyckel för push.
create or replace function public.vapid_public() returns text
language sql stable security definer set search_path = '' as $$
  select v from private.app_keys where k = 'vapid_public'
$$;
grant execute on function public.vapid_public() to anon, authenticated;

-- Spara (eller flytta över) en pushprenumeration till inloggad användare (även anonym).
create or replace function public.claim_push(p_endpoint text, p_p256dh text, p_auth text, p_ua text default null)
returns void language plpgsql security definer set search_path = '' as $$
begin
  if auth.uid() is null then raise exception 'Inte inloggad'; end if;
  insert into public.push_subs (endpoint, user_id, p256dh, auth, ua)
  values (p_endpoint, auth.uid(), p_p256dh, p_auth, left(p_ua, 200))
  on conflict (endpoint) do update
    set user_id = excluded.user_id, p256dh = excluded.p256dh, auth = excluded.auth, ua = excluded.ua;
end $$;
revoke all on function public.claim_push(text, text, text, text) from public, anon;
grant execute on function public.claim_push(text, text, text, text) to authenticated;

-- Ersätt påminnelserna för en nyckel (t.ex. 'park') med nya. p_items: [{due_at,title,body,url}]
create or replace function public.set_reminders(p_key text, p_items jsonb)
returns int language plpgsql security definer set search_path = '' as $$
declare n int;
begin
  if auth.uid() is null then raise exception 'Inte inloggad'; end if;
  delete from public.reminders where user_id = auth.uid() and key = p_key and sent_at is null;
  insert into public.reminders (user_id, key, due_at, title, body, url)
  select auth.uid(), p_key, (i ->> 'due_at')::timestamptz, left(i ->> 'title', 120), left(i ->> 'body', 300), left(i ->> 'url', 300)
  from jsonb_array_elements(coalesce(p_items, '[]'::jsonb)) i
  where (i ->> 'due_at')::timestamptz > now()
    and (i ->> 'due_at')::timestamptz < now() + interval '30 days'
  limit 10;
  get diagnostics n = row_count;
  return n;
end $$;
revoke all on function public.set_reminders(text, jsonb) from public, anon;
grant execute on function public.set_reminders(text, jsonb) to authenticated;

-- Ge användaren en familj (skapas första gången). Kräver e-postkonto.
create or replace function public.ensure_household() returns uuid
language plpgsql security definer set search_path = '' as $$
declare hid uuid;
begin
  if not public.is_email_user() then raise exception 'Logga in med e-post först'; end if;
  insert into public.profiles (id) values (auth.uid()) on conflict do nothing;
  select household_id into hid from public.members where user_id = auth.uid() order by joined_at limit 1;
  if hid is null then
    insert into public.households (created_by) values (auth.uid()) returning id into hid;
    insert into public.members (household_id, user_id, role) values (hid, auth.uid(), 'owner');
  end if;
  return hid;
end $$;
revoke all on function public.ensure_household() from public, anon;
grant execute on function public.ensure_household() to authenticated;

-- Skapa en inbjudningskod (gäller 7 dagar).
create or replace function public.create_invite() returns text
language plpgsql security definer set search_path = '' as $$
declare hid uuid; c text; alphabet text := 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
begin
  hid := public.ensure_household();
  delete from public.invites where expires_at < now();
  loop
    c := '';
    for i in 1..6 loop
      c := c || substr(alphabet, 1 + floor(random() * length(alphabet))::int, 1);
    end loop;
    exit when not exists (select 1 from public.invites where code = c);
  end loop;
  insert into public.invites (code, household_id, created_by) values (c, hid, auth.uid());
  return c;
end $$;
revoke all on function public.create_invite() from public, anon;
grant execute on function public.create_invite() to authenticated;

-- Gå med i en familj med kod. Har man en egen familj där man är ensam flyttas bilar och gator med.
create or replace function public.join_household(p_code text) returns uuid
language plpgsql security definer set search_path = '' as $$
declare hid uuid; old uuid;
begin
  if not public.is_email_user() then raise exception 'Logga in med e-post först'; end if;
  select household_id into hid from public.invites
   where code = upper(regexp_replace(p_code, '[^A-Za-z0-9]', '', 'g')) and expires_at > now();
  if hid is null then raise exception 'Koden finns inte eller har gått ut'; end if;
  insert into public.profiles (id) values (auth.uid()) on conflict do nothing;
  for old in select m.household_id from public.members m
              where m.user_id = auth.uid() and m.household_id <> hid
                and (select count(*) from public.members x where x.household_id = m.household_id) = 1
  loop
    insert into public.vehicles (household_id, reg, name)
      select hid, reg, name from public.vehicles where household_id = old on conflict do nothing;
    insert into public.streets (household_id, key, data, updated_at)
      select hid, key, data, updated_at from public.streets where household_id = old on conflict do nothing;
    update public.sessions set household_id = hid where household_id = old
      and not exists (select 1 from public.sessions s2 where s2.household_id = hid and s2.device_key = sessions.device_key);
    delete from public.households where id = old;
  end loop;
  insert into public.members (household_id, user_id) values (hid, auth.uid()) on conflict do nothing;
  return hid;
end $$;
revoke all on function public.join_household(text) from public, anon;
grant execute on function public.join_household(text) to authenticated;

-- Lämna familjen. Tom familj raderas.
create or replace function public.leave_household(p_household uuid) returns void
language plpgsql security definer set search_path = '' as $$
begin
  delete from public.members where household_id = p_household and user_id = auth.uid();
  delete from public.households h where h.id = p_household
    and not exists (select 1 from public.members m where m.household_id = h.id);
end $$;
revoke all on function public.leave_household(uuid) from public, anon;
grant execute on function public.leave_household(uuid) to authenticated;

-- Radera mitt konto och allt som bara är mitt.
create or replace function public.delete_me() returns void
language plpgsql security definer set search_path = '' as $$
declare uid uuid := auth.uid();
begin
  if uid is null then raise exception 'Inte inloggad'; end if;
  delete from public.households h
   where h.id in (select household_id from public.members where user_id = uid)
     and (select count(*) from public.members m where m.household_id = h.id) = 1;
  delete from auth.users where id = uid;
end $$;
revoke all on function public.delete_me() from public, anon;
grant execute on function public.delete_me() to authenticated;

-- Välkomstmejl en gång per konto (skickas av funktionen 'welcome' via Resend).
create or replace function public.request_welcome() returns boolean
language plpgsql security definer set search_path = '' as $$
declare em text; done timestamptz;
begin
  if not public.is_email_user() then return false; end if;
  insert into public.profiles (id) values (auth.uid()) on conflict do nothing;
  select welcomed_at into done from public.profiles where id = auth.uid();
  if done is not null then return false; end if;
  select email into em from auth.users where id = auth.uid();
  if em is null then return false; end if;
  update public.profiles set welcomed_at = now() where id = auth.uid();
  perform net.http_post(
    url := 'https://jubapugnyuapceyqmhik.supabase.co/functions/v1/welcome',
    headers := jsonb_build_object('Content-Type', 'application/json',
      'x-cron', (select v from private.app_keys where k = 'cron')),
    body := jsonb_build_object('email', em)
  );
  return true;
end $$;
revoke all on function public.request_welcome() from public, anon;
grant execute on function public.request_welcome() to authenticated;

-- ---------- Schemalagt: skicka pushpåminnelser varje minut ----------
create or replace function private.push_tick() returns void
language plpgsql security definer set search_path = '' as $$
begin
  if exists (select 1 from public.reminders where sent_at is null and due_at <= now() + interval '30 seconds') then
    perform net.http_post(
      url := 'https://jubapugnyuapceyqmhik.supabase.co/functions/v1/push-tick',
      headers := jsonb_build_object('Content-Type', 'application/json',
        'x-cron', (select v from private.app_keys where k = 'cron')),
      body := '{}'::jsonb
    );
  end if;
  delete from public.reminders where due_at < now() - interval '2 days';
  delete from public.invites where expires_at < now();
end $$;

select cron.unschedule(jobid) from cron.job where jobname = 'minp-push';
select cron.schedule('minp-push', '* * * * *', 'select private.push_tick()');
