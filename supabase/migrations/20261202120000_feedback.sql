-- Tyck till / Rapportera fel (ersätter Netlify Forms). Alla får skicka in, ingen får läsa via appen.
-- Läs svaren i Supabase: Table Editor -> feedback.
create table if not exists public.feedback (
  id bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  typ text not null default '' check (char_length(typ) <= 40),
  text text not null check (char_length(text) between 3 and 4000),
  epost text not null default '' check (char_length(epost) <= 200),
  plats text not null default '' check (char_length(plats) <= 600),
  version text not null default '' check (char_length(version) <= 40)
);
alter table public.feedback enable row level security;
drop policy if exists feedback_insert on public.feedback;
create policy feedback_insert on public.feedback for insert to anon, authenticated with check (true);
grant insert on public.feedback to anon, authenticated;
