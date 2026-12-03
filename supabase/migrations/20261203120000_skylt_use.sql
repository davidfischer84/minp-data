-- Räknare för skylt-skanningen (skydd mot missbruk). Bara funktionen 'skylt' skriver hit, med servicenyckel.
create table if not exists private.skylt_use (
  day date not null default (now() at time zone 'utc')::date,
  who text not null,
  n int not null default 0,
  primary key (day, who)
);
revoke all on private.skylt_use from public, anon, authenticated;
