// Skickar pushpåminnelser som har förfallit. Anropas varje minut av pg_cron (private.push_tick).
import postgres from 'npm:postgres@3.4.5';
import webpush from 'npm:web-push@3.6.7';

const sql = postgres(Deno.env.get('SUPABASE_DB_URL')!, { prepare: false, max: 2 });

// Webbläsarnas egna pushtjänster (Chrome, Firefox, Safari, Edge). Samma lista som i claim_push.
const TJANST = /^https:\/\/([a-z0-9-]+\.)*(googleapis\.com|google\.com|mozilla\.com|push\.apple\.com|notify\.windows\.com)\//;

Deno.serve(async (req) => {
  const keys: Record<string, string> = Object.fromEntries(
    (await sql`select k, v from private.app_keys`).map((r) => [r.k, r.v]),
  );
  if (!keys.cron || req.headers.get('x-cron') !== keys.cron) return new Response('nej', { status: 401 });
  if (!keys.vapid_public || !keys.vapid_private) return new Response('VAPID saknas', { status: 500 });
  webpush.setVapidDetails('mailto:support@minp.se', keys.vapid_public, keys.vapid_private);

  const due = await sql`
    update public.reminders set sent_at = now()
    where id in (
      select id from public.reminders
      where sent_at is null and due_at <= now() + interval '30 seconds' and due_at > now() - interval '30 minutes'
      order by due_at limit 200 for update skip locked)
    returning id, user_id, key, title, body, url`;

  let sent = 0, gone = 0, failed = 0;
  for (const r of due) {
    const subs = await sql`select endpoint, p256dh, auth from public.push_subs where user_id = ${r.user_id}`;
    const payload = JSON.stringify({ title: r.title, body: r.body || '', url: r.url || '/', tag: 'minp-' + r.key });
    for (const s of subs) {
      if (!TJANST.test(s.endpoint)) continue;
      try {
        await webpush.sendNotification({ endpoint: s.endpoint, keys: { p256dh: s.p256dh, auth: s.auth } }, payload,
          { TTL: 1800, urgency: 'high' });
        sent++;
      } catch (e) {
        const code = (e as { statusCode?: number }).statusCode;
        if (code === 404 || code === 410) {
          await sql`delete from public.push_subs where endpoint = ${s.endpoint}`;
          gone++;
        } else {
          failed++;
          console.error('push misslyckades', code, String((e as Error).message || e).slice(0, 200));
        }
      }
    }
  }
  return Response.json({ reminders: due.length, sent, gone, failed });
});
