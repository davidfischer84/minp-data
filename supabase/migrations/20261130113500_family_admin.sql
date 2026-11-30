-- Familjeadministration: se och hantera inbjudningar, se medlemmar med e-post, ta bort medlemmar.
alter table public.invites add column if not exists uses int not null default 0;
alter table public.invites add column if not exists created_at timestamptz not null default now();
alter table public.members add column if not exists invited_by uuid references auth.users on delete set null;

-- Medlemmar i min familj, med e-post (syns bara för familjen).
create or replace function public.family_members()
returns table (user_id uuid, name text, email text, role text, joined_at timestamptz, invited_by_email text)
language sql stable security definer set search_path = '' as $$
  select m.user_id, m.name, u.email::text, m.role, m.joined_at, iu.email::text
  from public.members m
  join auth.users u on u.id = m.user_id
  left join auth.users iu on iu.id = m.invited_by
  where m.household_id in (select public.my_households())
  order by m.joined_at
$$;
revoke all on function public.family_members() from public, anon;
grant execute on function public.family_members() to authenticated;

-- Aktiva inbjudningar i min familj.
create or replace function public.list_invites()
returns table (code text, created_at timestamptz, expires_at timestamptz, uses int, created_by_email text, mine boolean)
language sql stable security definer set search_path = '' as $$
  select i.code, i.created_at, i.expires_at, i.uses, u.email::text, i.created_by = auth.uid()
  from public.invites i left join auth.users u on u.id = i.created_by
  where i.household_id in (select public.my_households()) and i.expires_at > now()
  order by i.created_at desc
$$;
revoke all on function public.list_invites() from public, anon;
grant execute on function public.list_invites() to authenticated;

create or replace function public.revoke_invite(p_code text) returns void
language sql security definer set search_path = '' as $$
  delete from public.invites where code = p_code and household_id in (select public.my_households())
$$;
revoke all on function public.revoke_invite(text) from public, anon;
grant execute on function public.revoke_invite(text) to authenticated;

create or replace function public.extend_invite(p_code text) returns timestamptz
language sql security definer set search_path = '' as $$
  update public.invites set expires_at = greatest(expires_at, now()) + interval '7 days'
  where code = p_code and household_id in (select public.my_households())
  returning expires_at
$$;
revoke all on function public.extend_invite(text) from public, anon;
grant execute on function public.extend_invite(text) to authenticated;

-- Den som skapade familjen kan ta bort andra medlemmar.
create or replace function public.remove_member(p_user uuid) returns void
language plpgsql security definer set search_path = '' as $$
declare hid uuid;
begin
  select household_id into hid from public.members where user_id = auth.uid() and role = 'owner' limit 1;
  if hid is null then raise exception 'Bara den som skapade familjen kan ta bort medlemmar'; end if;
  if p_user = auth.uid() then raise exception 'Du kan inte ta bort dig själv här'; end if;
  delete from public.members where household_id = hid and user_id = p_user;
end $$;
revoke all on function public.remove_member(uuid) from public, anon;
grant execute on function public.remove_member(uuid) to authenticated;

-- Gå med: räkna användningar och spara vem som bjöd in.
create or replace function public.join_household(p_code text) returns uuid
language plpgsql security definer set search_path = '' as $$
declare hid uuid; inv uuid; old uuid; c text := upper(regexp_replace(p_code, '[^A-Za-z0-9]', '', 'g'));
begin
  if not public.is_email_user() then raise exception 'Logga in med e-post först'; end if;
  select household_id, created_by into hid, inv from public.invites where code = c and expires_at > now();
  if hid is null then raise exception 'Koden finns inte eller har gått ut'; end if;
  if exists (select 1 from public.members where household_id = hid and user_id = auth.uid()) then return hid; end if;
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
  insert into public.members (household_id, user_id, invited_by) values (hid, auth.uid(), inv) on conflict do nothing;
  update public.invites set uses = uses + 1 where code = c;
  return hid;
end $$;
