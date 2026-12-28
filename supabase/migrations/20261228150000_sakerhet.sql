-- Säkerhetsgenomgång 28 december 2026: snävare rättigheter och skydd mot missbruk.
-- Appen använder redan bara det som är kvar, så inget ändras för den som använder den.

-- 1. I familjen får man bara ändra sitt eget namn (och familjens namn), inte vilken familj man hör till eller sin roll.
revoke update on public.members from authenticated;
grant update (name) on public.members to authenticated;
revoke update on public.households from authenticated;
grant update (name) on public.households to authenticated;

-- 2. Pushadresser och påminnelser sparas bara genom funktionerna claim_push och set_reminders.
revoke insert, update on public.push_subs from authenticated;
revoke insert, update, delete on public.reminders from authenticated;

-- 3. Bara webbläsarnas egna pushtjänster godtas som mottagare, och högst tio enheter per användare.
create or replace function public.claim_push(p_endpoint text, p_p256dh text, p_auth text, p_ua text default null)
returns void language plpgsql security definer set search_path = '' as $$
begin
  if auth.uid() is null then raise exception 'Inte inloggad'; end if;
  if coalesce(p_endpoint, '') !~ '^https://([a-z0-9-]+\.)*(googleapis\.com|google\.com|mozilla\.com|push\.apple\.com|notify\.windows\.com)/'
     or length(p_endpoint) > 1000 or length(p_p256dh) > 200 or length(p_auth) > 100 then
    raise exception 'Okänd pushtjänst';
  end if;
  insert into public.push_subs (endpoint, user_id, p256dh, auth, ua)
  values (p_endpoint, auth.uid(), p_p256dh, p_auth, left(p_ua, 200))
  on conflict (endpoint) do update
    set user_id = excluded.user_id, p256dh = excluded.p256dh, auth = excluded.auth, ua = excluded.ua, created_at = now();
  delete from public.push_subs where user_id = auth.uid() and endpoint not in (
    select s.endpoint from public.push_subs s where s.user_id = auth.uid() order by s.created_at desc, s.endpoint limit 10);
end $$;

-- 4. Högst 40 väntande påminnelser per användare, och länken i en notis går alltid till appen.
create or replace function public.set_reminders(p_key text, p_items jsonb)
returns int language plpgsql security definer set search_path = '' as $$
declare n int;
begin
  if auth.uid() is null then raise exception 'Inte inloggad'; end if;
  if coalesce(length(p_key), 0) not between 1 and 40 then raise exception 'Fel nyckel'; end if;
  delete from public.reminders where user_id = auth.uid() and key = p_key and sent_at is null;
  if (select count(*) from public.reminders where user_id = auth.uid() and sent_at is null) > 30 then
    raise exception 'För många påminnelser';
  end if;
  insert into public.reminders (user_id, key, due_at, title, body, url)
  select auth.uid(), p_key, (i ->> 'due_at')::timestamptz, left(i ->> 'title', 120), left(i ->> 'body', 300),
         case when i ->> 'url' ~ '^/([^/\\]|$)' then left(i ->> 'url', 300) else '/' end
  from jsonb_array_elements(coalesce(p_items, '[]'::jsonb)) i
  where (i ->> 'due_at')::timestamptz > now()
    and (i ->> 'due_at')::timestamptz < now() + interval '30 days'
  limit 10;
  get diagnostics n = row_count;
  return n;
end $$;

-- 5. Inbjudningskoder: åtta tecken i stället för sex, dragna med säker slump. Gamla koder gäller tills de går ut.
create or replace function public.create_invite() returns text
language plpgsql security definer set search_path = '' as $$
declare hid uuid; c text; b bytea; i int; alphabet text := 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
begin
  hid := public.ensure_household();
  delete from public.invites where expires_at < now();
  loop
    b := uuid_send(gen_random_uuid()) || uuid_send(gen_random_uuid());
    c := '';
    foreach i in array array[0, 1, 2, 3, 16, 17, 18, 19] loop
      c := c || substr(alphabet, 1 + get_byte(b, i) % 32, 1);
    end loop;
    exit when not exists (select 1 from public.invites where code = c);
  end loop;
  insert into public.invites (code, household_id, created_by) values (c, hid, auth.uid());
  return c;
end $$;

-- 6. När någon tas bort ur familjen slutar familjens aktiva koder att gälla, så att personen inte kan gå med igen med en gammal kod.
create or replace function public.remove_member(p_user uuid) returns void
language plpgsql security definer set search_path = '' as $$
declare hid uuid;
begin
  select household_id into hid from public.members where user_id = auth.uid() and role = 'owner' limit 1;
  if hid is null then raise exception 'Bara den som skapade familjen kan ta bort medlemmar'; end if;
  if p_user = auth.uid() then raise exception 'Du kan inte ta bort dig själv här'; end if;
  delete from public.members where household_id = hid and user_id = p_user;
  if found then delete from public.invites where household_id = hid; end if;
end $$;

-- 7. Tyck till: bara de fälten som appen skickar, högst 200 inskick per timme totalt och högst 10 mejl per timme (40 per dygn).
revoke insert on public.feedback from anon, authenticated;
grant insert (typ, text, epost, plats, version) on public.feedback to anon, authenticated;
create index if not exists feedback_created on public.feedback (created_at);
create or replace function public.notify_feedback() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if (select count(*) from public.feedback where created_at > now() - interval '1 hour') > 200 then
    raise exception 'För många inskick just nu';
  end if;
  if (select count(*) from public.feedback where created_at > now() - interval '1 hour') > 10
     or (select count(*) from public.feedback where created_at > now() - interval '1 day') > 40 then
    return new;
  end if;
  begin
    perform net.http_post(
      url := 'https://jubapugnyuapceyqmhik.supabase.co/functions/v1/feedback-mail',
      headers := jsonb_build_object('Content-Type', 'application/json',
        'x-cron', (select v from private.app_keys where k = 'cron')),
      body := to_jsonb(new));
  exception when others then
    null;
  end;
  return new;
end $$;

-- 8. Fast sökväg även här (övriga funktioner har det redan).
alter function public.is_email_user() set search_path = '';
