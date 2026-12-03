// Läser en parkeringsskylt på en bild med Claude och svarar med JSON-texten.
// GET  -> {on:true} om funktionen är påslagen (ANTHROPIC_API_KEY finns), så appen vet om knappen ska visas.
// POST {prompt, image(base64 jpeg)} -> {text}. Begränsas per IP och totalt per dygn.
import postgres from 'npm:postgres@3.4.5';

const sql = postgres(Deno.env.get('SUPABASE_DB_URL')!, { prepare: false, max: 1 });
const KEY = Deno.env.get('ANTHROPIC_API_KEY');
const MODEL = Deno.env.get('SKYLT_MODEL') || 'claude-sonnet-5-5';
const PER_IP = +(Deno.env.get('SKYLT_PER_IP') || 15);
const TOTAL = +(Deno.env.get('SKYLT_TOTAL') || 400);
const PREFIX = 'Du tolkar svenska parkeringsskyltar på bilden åt en bilist.';
const CORS = {
  'Access-Control-Allow-Origin': '*',
  'Access-Control-Allow-Headers': 'apikey, authorization, content-type, x-client-info',
  'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
};
const out = (o: unknown, status = 200) =>
  new Response(JSON.stringify(o), { status, headers: { ...CORS, 'Content-Type': 'application/json' } });

async function sha(s: string) {
  const b = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(s));
  return [...new Uint8Array(b)].slice(0, 12).map((x) => x.toString(16).padStart(2, '0')).join('');
}

Deno.serve(async (req) => {
  if (req.method === 'OPTIONS') return new Response(null, { status: 204, headers: CORS });
  if (req.method === 'GET') return out({ on: !!KEY });
  if (req.method !== 'POST') return out({ error: 'metod' }, 405);
  if (!KEY) return out({ error: 'av' }, 503);

  const b = await req.json().catch(() => null);
  const prompt = b && typeof b.prompt === 'string' ? b.prompt : '';
  const image = b && typeof b.image === 'string' ? b.image : '';
  if (!prompt.startsWith(PREFIX) || prompt.length > 8000) return out({ error: 'prompt' }, 400);
  if (!image || image.length > 2_800_000 || !/^[A-Za-z0-9+/=]+$/.test(image)) return out({ error: 'bild' }, 400);

  const ip = (req.headers.get('x-forwarded-for') || '').split(',')[0].trim() || 'okand';
  const who = await sha('skylt|' + ip);
  const [mine] = await sql`
    insert into private.skylt_use (who, n) values (${who}, 1)
    on conflict (day, who) do update set n = private.skylt_use.n + 1 returning n`;
  const [tot] = await sql`
    insert into private.skylt_use (who, n) values ('_alla', 1)
    on conflict (day, who) do update set n = private.skylt_use.n + 1 returning n`;
  if (mine.n > PER_IP || tot.n > TOTAL) return out({ error: 'gräns' }, 429);

  const r = await fetch('https://api.anthropic.com/v1/messages', {
    method: 'POST',
    headers: { 'x-api-key': KEY, 'anthropic-version': '2023-06-01', 'content-type': 'application/json' },
    body: JSON.stringify({
      model: MODEL,
      max_tokens: 900,
      messages: [{
        role: 'user',
        content: [
          { type: 'image', source: { type: 'base64', media_type: 'image/jpeg', data: image } },
          { type: 'text', text: prompt },
        ],
      }],
    }),
  });
  if (!r.ok) {
    console.error('anthropic', r.status, (await r.text()).slice(0, 300));
    return out({ error: 'tolk' }, 502);
  }
  const j = await r.json();
  const text = (j.content || []).filter((c: { type: string }) => c.type === 'text').map((c: { text: string }) => c.text).join('');
  return out({ text });
});
