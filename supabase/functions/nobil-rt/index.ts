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
  const ENDPOINT = 'https://api.data.enova.no/nobil/real-time/v1/Realtime';
  const r = await fetch(ENDPOINT, { method: 'POST', headers: { 'x-api-key': key, 'Content-Type': 'application/json' }, body: '{}' });
  const t = await r.text();
  if (!r.ok) return log({ at: new Date().toISOString(), err: `token ${r.status}: ${t.slice(0, 200)}` });
  // Svaret (GetAccessTokenResponse) innehåller en wss-adress någonstans: leta rekursivt.
  const find = (v: unknown): string => {
    if (typeof v === 'string') return v.startsWith('wss') ? v : '';
    if (v && typeof v === 'object') for (const x of Object.values(v)) { const f = find(x); if (f) return f; }
    return '';
  };
  let url = '';
  try { url = find(JSON.parse(t)); } catch { url = t.trim().replace(/^"|"$/g, ''); }
  if (!url.startsWith('wss')) return log({ at: new Date().toISOString(), err: 'ingen wss-adress', keys: (() => { try { return Object.keys(JSON.parse(t)); } catch { return []; } })() });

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
        if (u.nobilId.startsWith('SWE')) latest.set(id, { n: u.nobilId.replace(/_0+(\d)/, '_$1'), s: u.status.toUpperCase() });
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
