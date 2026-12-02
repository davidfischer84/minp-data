-- Mejla vid ny Tyck till. Triggern anropar funktionen 'feedback-mail' (Resend) och får aldrig stoppa själva inskicket.
create or replace function public.notify_feedback() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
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
revoke all on function public.notify_feedback() from public, anon, authenticated;
drop trigger if exists feedback_notify on public.feedback;
create trigger feedback_notify after insert on public.feedback for each row execute function public.notify_feedback();
