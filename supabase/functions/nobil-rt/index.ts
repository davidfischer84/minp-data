// Lyssnar på NOBIL:s realtidsström (via Enova) i ca 50 s per minut och sparar senaste status per laddpunkt i Sverige.
import postgres from 'npm:postgres@3.4.5';

const sql = postgres(Deno.env.get('SUPABASE_DB_URL')!, { prepare: false, max: 2 });
type U = { nobilId?: string; evseUId?: string; evseUid?: string; status?: string };

function parse(raw: string): U[] {
  try {
    let j = JSON.parse(raw);
    if (j && typeof j === 'object' && !Array.isArray(j) && 'data' in j && (j.type === 'message' || j.event)) j = j.data;
    if (typeof j === 'string') j = JSON.parse(j);
    return Array.isArray(j) ? j : [j];
  } catch { return []; }
}

async function run() {
  const key = Deno.env.get('ENOVA_API_KEY');
  const log = async (o: unknown) => {
    await sql`insert into private.app_keys (k, v) values ('nobil_last', ${JSON.stringify(o).slice(0, 3000)})
              on conflict (k) do update set v = excluded.v`;
  };
  if (!key) return log({ at: new Date().toISOString(), err: 'ENOVA_API_KEY saknas' });
  // Produktionsadressen är inte helt dokumenterad: prova kända varianter, den som fungerar sparas.
  const known = (await sql`select v from private.app_keys where k = 'enova_url'`)[0]?.v;
  const urls = [known, Deno.env.get('ENOVA_URL'), 'https://api.data.enova.no/real-time/v1/Realtime',
    'https://data.enova.no/real-time/v1/Realtime', 'https://api.enova.no/real-time/v1/Realtime',
    'https://data.enova.no/api/real-time/v1/Realtime', 'https://api.data.enova.no/nobil/real-time/v1/Realtime'].filter(Boolean) as string[];
  let r: Response | null = null, t = '', used = '';
  const tried: string[] = [];
  for (const u of [...new Set(urls)]) {
    r = await fetch(u, { headers: { 'x-api-key': key, 'Ocp-Apim-Subscription-Key': key } });
    t = await r.text();
    tried.push(`${u} → ${r.status}`);
    if (r.ok && /wss:/.test(t)) { used = u; break; }
  }
  if (!used) return log({ at: new Date().toISOString(), err: 'ingen adress gav wss', tried, last: t.slice(0, 150) });
  if (used !== known) await sql`insert into private.app_keys (k, v) values ('enova_url', ${used}) on conflict (k) do update set v = excluded.v`;
  let url = t.trim().replace(/^"|"$/g, '');
  try {
    const j = JSON.parse(t);
    if (typeof j === 'string') url = j;
    else url = j.url || j.uri || j.websocketUrl || j.wssUrl ||
      (Object.values(j).find((v) => typeof v === 'string' && (v as string).startsWith('wss')) as string) || '';
  } catch { /* ren text */ }
  if (!url.startsWith('wss')) return log({ at: new Date().toISOString(), err: 'ingen wss-adress', body: t.slice(0, 200) });

  const latest = new Map<string, { n: string; s: string }>();
  let msgs = 0, updates = 0;
  const samples: string[] = [];
  await new Promise<void>((res) => {
    const ws = new WebSocket(url);
    const end = setTimeout(() => { try { ws.close(); } catch { /**/ } res(); }, 50000);
    ws.onmessage = (ev) => {
      msgs++;
      const raw = typeof ev.data === 'string' ? ev.data : '';
      if (samples.length < 3) samples.push(raw.slice(0, 300));
      for (const u of parse(raw)) {
        const id = u.evseUId || u.evseUid;
        if (!id || !u.nobilId || !u.status) continue;
        updates++;
        if (u.nobilId.startsWith('SWE')) latest.set(id, { n: u.nobilId, s: u.status.toUpperCase() });
      }
    };
    ws.onerror = () => { clearTimeout(end); res(); };
    ws.onclose = () => { clearTimeout(end); res(); };
  });
  const rows = [...latest].map(([evse_uid, v]) => ({ evse_uid, nobil_id: v.n, status: v.s, updated_at: new Date() }));
  for (let i = 0; i < rows.length; i += 500) {
    await sql`insert into public.charger_status ${sql(rows.slice(i, i + 500))}
              on conflict (evse_uid) do update set nobil_id = excluded.nobil_id, status = excluded.status, updated_at = excluded.updated_at`;
  }
  await log({ at: new Date().toISOString(), msgs, updates, saved: rows.length, samples });
}

Deno.serve(async (req) => {
  const [row] = await sql`select v from private.app_keys where k = 'cron'`;
  if (!row || req.headers.get('x-cron') !== row.v) return new Response('nej', { status: 401 });
  // @ts-ignore EdgeRuntime finns i Supabase
  EdgeRuntime.waitUntil(run().catch((e) => console.error('nobil-rt', String(e).slice(0, 300))));
  return new Response('startad', { status: 202 });
});
