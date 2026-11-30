// Välkomstmejl när någon skapar konto. Anropas från databasen (public.request_welcome) med hemlig nyckel.
import postgres from 'npm:postgres@3.4.5';

const sql = postgres(Deno.env.get('SUPABASE_DB_URL')!, { prepare: false, max: 1 });

const text = `Hej och välkommen till Min P!

Ditt konto är klart. Med det kan du:
- få pushnotiser innan parkeringstiden går ut
- spara bilar och Mina gator, och se dem på alla dina enheter
- dela bilar och parkeringar med familjen (Konto → Bjud in)

Villkoren och hur vi hanterar dina uppgifter hittar du under "Om appen" i Min P.
Du kan när som helst radera ditt konto under Konto i appen.

Kom ihåg: Min P är vägledning, inte garanti. Skylten på plats gäller alltid.

Frågor? Svara på det här mejlet eller skriv till support@minp.se.

Vänliga hälsningar
Min P
https://minp.se`;

const html = `<!doctype html><html lang="sv"><body style="margin:0;background:#f3f6fa;font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;color:#14243a">
<div style="max-width:520px;margin:0 auto;padding:24px">
<div style="background:#0a55a8;color:#fff;border-radius:14px 14px 0 0;padding:20px 24px;font-size:22px;font-weight:800">Min P <span style="font-weight:400;font-size:15px;opacity:.85">Får jag stå här?</span></div>
<div style="background:#fff;border-radius:0 0 14px 14px;padding:24px;line-height:1.55">
<p style="margin-top:0"><b>Välkommen!</b> Ditt konto är klart. Med det kan du:</p>
<ul style="padding-left:20px"><li>få pushnotiser innan parkeringstiden går ut</li><li>spara bilar och Mina gator, och se dem på alla dina enheter</li><li>dela bilar och parkeringar med familjen (Konto → Bjud in)</li></ul>
<p>Villkoren och hur vi hanterar dina uppgifter hittar du under <b>Om appen</b>. Du kan när som helst radera ditt konto under <b>Konto</b>.</p>
<p style="background:#fff3cd;border-radius:10px;padding:10px 12px;color:#5c4400">Min P är vägledning, inte garanti. Skylten på plats gäller alltid.</p>
<p><a href="https://minp.se" style="display:inline-block;background:#0a55a8;color:#fff;text-decoration:none;font-weight:700;padding:12px 18px;border-radius:10px">Öppna Min P</a></p>
<p style="font-size:13px;color:#5b6b80;margin-bottom:0">Frågor? Svara på mejlet eller skriv till <a href="mailto:support@minp.se">support@minp.se</a>.</p>
</div></div></body></html>`;

Deno.serve(async (req) => {
  const [row] = await sql`select v from private.app_keys where k = 'cron'`;
  if (!row || req.headers.get('x-cron') !== row.v) return new Response('nej', { status: 401 });
  const { email } = await req.json().catch(() => ({}));
  if (!email || !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) return new Response('e-post saknas', { status: 400 });
  const key = Deno.env.get('RESEND_API_KEY');
  if (!key) return new Response('RESEND_API_KEY saknas', { status: 503 });
  const r = await fetch('https://api.resend.com/emails', {
    method: 'POST',
    headers: { Authorization: `Bearer ${key}`, 'Content-Type': 'application/json' },
    body: JSON.stringify({
      from: 'Min P <hej@minp.se>', to: [email], reply_to: 'support@minp.se',
      subject: 'Välkommen till Min P', text, html,
    }),
  });
  if (!r.ok) console.error('resend', r.status, (await r.text()).slice(0, 300));
  return new Response(r.ok ? 'ok' : 'fel', { status: r.ok ? 200 : 502 });
});
