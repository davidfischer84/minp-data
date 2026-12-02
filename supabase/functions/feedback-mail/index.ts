// Mejlar David när någon skickar Tyck till. Anropas från databasen (trigger på public.feedback) med hemlig nyckel.
import postgres from 'npm:postgres@3.4.5';

const sql = postgres(Deno.env.get('SUPABASE_DB_URL')!, { prepare: false, max: 1 });
const TO = Deno.env.get('FEEDBACK_TO') || 'david.fischer.84@protonmail.com';
const esc = (s: string) => s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]!));

Deno.serve(async (req) => {
  const [row] = await sql`select v from private.app_keys where k = 'cron'`;
  if (!row || req.headers.get('x-cron') !== row.v) return new Response('nej', { status: 401 });
  const f = await req.json().catch(() => null);
  if (!f || typeof f.text !== 'string') return new Response('data saknas', { status: 400 });
  const key = Deno.env.get('RESEND_API_KEY');
  if (!key) return new Response('RESEND_API_KEY saknas', { status: 503 });
  const typ = String(f.typ || 'Tyck till').slice(0, 40);
  const epost = String(f.epost || '').slice(0, 200);
  const text = `${typ}\n\n${f.text}\n\nPlats: ${f.plats || '-'}\nE-post: ${epost || '-'}\nVersion: ${f.version || '-'}\nTid: ${f.created_at || ''}`;
  const html = `<p><b>${esc(typ)}</b></p><p style="white-space:pre-wrap">${esc(String(f.text))}</p><hr><p style="color:#5b6b80;font-size:13px">Plats: ${esc(String(f.plats || '-'))}<br>E-post: ${esc(epost || '-')}<br>Version: ${esc(String(f.version || '-'))}<br>Tid: ${esc(String(f.created_at || ''))}</p>`;
  const body: Record<string, unknown> = {
    from: 'Min P <hej@minp.se>', to: [TO], subject: `Min P: ${typ}`, text, html,
  };
  if (/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(epost)) body.reply_to = epost;
  const r = await fetch('https://api.resend.com/emails', {
    method: 'POST', headers: { Authorization: `Bearer ${key}`, 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  });
  if (!r.ok) console.error('resend', r.status, (await r.text()).slice(0, 300));
  return new Response(r.ok ? 'ok' : 'fel', { status: r.ok ? 200 : 502 });
});
