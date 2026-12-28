"""Engångs-/återkommande inställningar för Min P:s Supabase-projekt via Management API.

Körs av .github/workflows/backend.yml. Skriver aldrig ut hemligheter.
- skapar VAPID-nycklar för push om de saknas (sparas i private.app_keys)
- ställer in inloggning: e-postkod, anonyma användare (för push utan konto), minp.se som adress
- om RESEND_API_KEY finns: egen SMTP via Resend och svenska mejlmallar
- röktest
"""
import json, os, subprocess, sys, urllib.request, urllib.error

REF = os.environ['REF']
TOKEN = os.environ['SUPABASE_ACCESS_TOKEN']
API = f'https://api.supabase.com/v1/projects/{REF}'
PUB = os.environ.get('PUBLISHABLE', '')


def call(method, url, body=None, headers=None):
    h = {'Authorization': f'Bearer {TOKEN}', 'Content-Type': 'application/json', 'User-Agent': 'minp-setup'}
    h.update(headers or {})
    req = urllib.request.Request(url, method=method, headers=h,
                                 data=None if body is None else json.dumps(body).encode())
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            t = r.read().decode()
            try:
                return r.status, json.loads(t)
            except ValueError:
                return r.status, t
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:500]


def query(q):
    s, r = call('POST', f'{API}/database/query', {'query': q})
    if s >= 300:
        sys.exit(f'SQL-fel {s}: {r}')
    return r


# 1. VAPID
have = query("select count(*)::int as n from private.app_keys where k in ('vapid_public','vapid_private')")
if have[0]['n'] < 2:
    out = subprocess.run(['npx', '-y', 'web-push@3.6.7', 'generate-vapid-keys', '--json'],
                         capture_output=True, text=True, check=True).stdout
    k = json.loads(out)
    pub, priv = k['publicKey'], k['privateKey']
    assert all(c.isalnum() or c in '-_' for c in pub + priv)
    query(f"insert into private.app_keys(k,v) values ('vapid_public','{pub}'),('vapid_private','{priv}') "
          "on conflict (k) do nothing")
    print('VAPID-nycklar skapade')
else:
    print('VAPID-nycklar finns redan')

# 2. Inloggning
base = {
    'site_url': 'https://minp.se',
    'uri_allow_list': 'https://minp.se/**,https://www.minp.se/**,https://min-p.netlify.app/**',
    'external_anonymous_users_enabled': True,
    'external_email_enabled': True,
    'mailer_autoconfirm': False,
    'mailer_otp_length': 6,
    'mailer_otp_exp': 900,
    'jwt_exp': 3600,
}
s, r = call('PATCH', f'{API}/config/auth', base)
print('Inloggningsinställningar:', s, '' if s < 300 else r)
s, cur = call('GET', f'{API}/config/auth')
if s < 300:
    print('Kontroll:', {k: cur.get(k) for k in ['external_anonymous_users_enabled', 'mailer_otp_length', 'site_url', 'smtp_host']})
import time; time.sleep(8)

resend = os.environ.get('RESEND_API_KEY', '')
if resend:
    mail = lambda rubrik: f'''<div style="font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;max-width:480px;margin:0 auto;padding:20px;color:#14243a">
<div style="background:#0a55a8;color:#fff;border-radius:12px;padding:14px 18px;font-size:20px;font-weight:800">Min P</div>
<p style="font-size:16px">{rubrik}</p>
<p style="font-size:34px;font-weight:800;letter-spacing:6px;margin:10px 0">{{{{ .Token }}}}</p>
<p style="color:#5b6b80;font-size:14px">Skriv in koden i appen. Den gäller i 15 minuter. Har du inte bett om koden kan du strunta i mejlet.</p>
<p style="color:#5b6b80;font-size:13px">Min P · <a href="https://minp.se">minp.se</a> · support@minp.se</p></div>'''
    smtp = {
        'smtp_admin_email': 'no-reply@minp.se',
        'smtp_sender_name': 'Min P',
        'smtp_host': 'smtp.resend.com',
        'smtp_port': '465',
        'smtp_user': 'resend',
        'smtp_pass': resend,
        'smtp_max_frequency': 30,
        'rate_limit_email_sent': 100,
        'mailer_subjects_magic_link': 'Din kod till Min P',
        'mailer_templates_magic_link_content': mail('Här är din inloggningskod:'),
        'mailer_subjects_confirmation': 'Din kod till Min P',
        'mailer_templates_confirmation_content': mail('Välkommen! Här är koden för att skapa ditt konto:'),
        'mailer_subjects_email_change': 'Bekräfta din e-post för Min P',
        'mailer_templates_email_change_content': mail('Här är koden för att bekräfta din nya e-postadress:'),
    }
    s, r = call('PATCH', f'{API}/config/auth', smtp)
    print('E-post via Resend:', s, '' if s < 300 else r)
else:
    print('RESEND_API_KEY saknas ännu: Supabase skickar en inloggningslänk med sin standardmall.')

# 3. Röktest
print('NOBIL realtid senast:', query("select v from private.app_keys where k='nobil_last'"))
print('Laddpunkter med status:', query("select status, count(*)::int n from public.charger_status group by 1 order by 2 desc"))
print('Cron-jobb:', query("select jobname, schedule, active from cron.job"))
print('Pushadresser som inte hör till en känd pushtjänst (ska vara 0):', query("select count(*)::int n from public.push_subs where endpoint !~ '^https://([a-z0-9-]+[.])*(googleapis[.]com|google[.]com|mozilla[.]com|push[.]apple[.]com|notify[.]windows[.]com)/'")[0]['n'])
print('Tabeller:', [r['t'] for r in query(
    "select table_name as t from information_schema.tables where table_schema='public' order by 1")])
if PUB:
    url = f'https://{REF}.supabase.co'
    s, r = call('POST', f'{url}/rest/v1/rpc/vapid_public', {}, {'apikey': PUB, 'Authorization': f'Bearer {PUB}'})
    print('vapid_public (publik nyckel):', s, r if s < 300 else r)
    s, r = call('POST', f'{url}/auth/v1/signup', {}, {'apikey': PUB, 'Authorization': f'Bearer {PUB}'})
    if s < 300 and isinstance(r, dict) and r.get('access_token'):
        at = r['access_token']
        hdr = {'apikey': PUB, 'Authorization': f'Bearer {at}'}
        s2, r2 = call('POST', f'{url}/rest/v1/rpc/set_reminders',
                      {'p_key': 'test', 'p_items': []}, hdr)
        print('Anonym inloggning + set_reminders:', s2, r2)
        s3, r3 = call('POST', f'{url}/rest/v1/rpc/ensure_household', {}, hdr)
        print('ensure_household som anonym (ska nekas):', s3, str(r3)[:120])
        query(f"delete from auth.users where id = '{r['user']['id']}'")
    else:
        print('Anonym inloggning misslyckades:', s, str(r)[:300])
    cron = query("select v from private.app_keys where k='cron'")[0]['v']
    print(f'::add-mask::{cron}')
    s, r = call('POST', f'{url}/functions/v1/push-tick', {}, {'x-cron': cron, 'apikey': PUB})
    print('push-tick:', s, r)
    s, r = call('POST', f'{url}/functions/v1/push-tick', {}, {'x-cron': 'fel', 'apikey': PUB})
    print('push-tick med fel nyckel (ska vara 401):', s)

# 3b. Röktest av 'aker' (påminnelse när bilen startar). Anropas utan nycklar, precis som Genvägar gör. Bara allmänna gator.
import secrets as _r, urllib.parse as _u
def _aker(**q):
    for i in range(4):  # en ny funktion kan behöva några sekunder efter driftsättning
        try:
            with urllib.request.urlopen(f'https://{REF}.supabase.co/functions/v1/aker?' + _u.urlencode(q), timeout=40) as r:
                return r.read().decode()
        except urllib.error.HTTPError as e:
            t = f'HTTP {e.code} {e.read().decode()[:160]}'
        except Exception as e:
            t = repr(e)[:160]
        time.sleep(6)
    return t
_k, _horn, _valla = 'test-' + _r.token_hex(8), dict(lat='59,31961', lon='18,06744'), dict(lat='58,40024', lon='15,58463')
_fel = 0
for _namn, _q, _vill in [
    ('Hornsgatan vardag 10 (avgift)', dict(_horn, t='2026-12-28T10:00'), 'avgift just nu'),
    ('Bondegatan söndag 12 (gratis)', dict(lat='59.31316', lon='18.08171', t='2027-01-10T12:00'), 'tyst: gratis'),
    ('Valla, Linköping (saknar uppgifter)', dict(_valla, t='2026-12-28T10:00'), 'om du har betalat'),
    ('välj bort', dict(_valla, kod=_k, tyst='1'), 'Klart. Du får ingen'),
    ('bortvald plats', dict(_valla, kod=_k), 'tyst: bortvald'),
    ('kartan: bortvald, 60 m bort', dict(kod=_k, lat='58.40078', lon='15.58463', koll='1'), '{"tyst":true,"platser":[[58.4'),
    ('kartan: inte bortvald, 700 m bort', dict(kod=_k, lat='58.4065', lon='15.58463', koll='1'), '{"tyst":false,"platser":[[58.4'),
    ('kartan: annan kod', dict(_valla, kod=_k[::-1], koll='1'), '{"tyst":false,"platser":[]}'),
    ('slå på igen', dict(_valla, kod=_k, tyst='0'), 'Klart. Du får påminnelser'),
    ('påminnelse igen', dict(_valla, kod=_k), 'Glöm inte'),
    ('kartan: inget kvar', dict(_valla, kod=_k, koll='1'), '{"tyst":false,"platser":[]}'),
    ('utan position', dict(kod=_k), 'ingen position'),
]:
    _s0 = time.time(); _svar = _aker(**_q); _ok = _vill in _svar; _fel += not _ok
    print('aker', 'OK ' if _ok else 'FEL', f'{time.time() - _s0:.1f}s', _namn, '->', _svar)
print('aker: rader kvar från testet (ska vara 0):', query(
    "select count(*)::int as n from private.aker_tyst where who = '" + __import__('hashlib').sha256(('aker|' + _k).encode()).hexdigest()[:32] + "'")[0]['n'])
if _fel:
    print(f'::warning::aker: {_fel} röktest misslyckades')

# 4. Röktest av konto, familj och radnivåsäkerhet med två tillfälliga testanvändare
if PUB:
    s, keys = call('GET', f'{API}/api-keys?reveal=true')
    srv = next((k.get('api_key') for k in (keys if isinstance(keys, list) else [])
                if k.get('name') == 'service_role' or k.get('type') == 'secret'), None)
    if not srv:
        print('Kontotest hoppas över (ingen servicenyckel):', s)
    else:
        print(f'::add-mask::{srv}')
        url = f'https://{REF}.supabase.co'
        adm = {'apikey': srv, 'Authorization': f'Bearer {srv}'}
        import secrets as _s
        users = []
        try:
            for n in ('a', 'b'):
                em, pw = f'delivered+minp-{n}-{_s.token_hex(4)}@resend.dev', _s.token_urlsafe(18)
                s, u = call('POST', f'{url}/auth/v1/admin/users', {'email': em, 'password': pw, 'email_confirm': True}, adm)
                assert s < 300, (s, u)
                users.append(u['id'])
                s, t = call('POST', f'{url}/auth/v1/token?grant_type=password', {'email': em, 'password': pw}, {'apikey': PUB})
                assert s < 300, (s, t)
                globals()['tok_' + n] = {'apikey': PUB, 'Authorization': f"Bearer {t['access_token']}"}
            A, B = tok_a, tok_b
            s, ha = call('POST', f'{url}/rest/v1/rpc/ensure_household', {}, A); print('A familj:', s)
            s, _ = call('POST', f'{url}/rest/v1/vehicles', {'household_id': ha, 'reg': 'ABC 123', 'name': 'Test'}, {**A, 'Prefer': 'return=minimal'}); print('A lägger till bil:', s)
            s, hb = call('POST', f'{url}/rest/v1/rpc/ensure_household', {}, B)
            s, v = call('GET', f'{url}/rest/v1/vehicles?select=reg', None, B); print('B ser A:s bil före inbjudan (ska vara []):', v)
            s, _ = call('POST', f'{url}/rest/v1/vehicles', {'household_id': ha, 'reg': 'HAX 666'}, {**B, 'Prefer': 'return=minimal'}); print('B skriver i A:s familj (ska nekas):', s)
            s, code = call('POST', f'{url}/rest/v1/rpc/create_invite', {}, A); print('Inbjudningskod skapad:', s, len(str(code)))
            s, hj = call('POST', f'{url}/rest/v1/rpc/join_household', {'p_code': code}, B); print('B går med:', s, hj == ha)
            s, v = call('GET', f'{url}/rest/v1/vehicles?select=reg', None, B); print('B ser nu bilen:', v)
            s, li = call('POST', f'{url}/rest/v1/rpc/list_invites', {}, A); print('Inbjudningar:', s, [(x['uses'], x['mine']) for x in li] if isinstance(li, list) else li)
            s, ex = call('POST', f'{url}/rest/v1/rpc/extend_invite', {'p_code': code}, A); print('Förlängd:', s)
            s, fm = call('POST', f'{url}/rest/v1/rpc/family_members', {}, B); print('Familj (B ser):', s, [(x['role'], bool(x['email']), bool(x['invited_by_email'])) for x in fm] if isinstance(fm, list) else fm)
            s, r = call('POST', f'{url}/rest/v1/rpc/remove_member', {'p_user': users[0]}, B); print('B försöker ta bort ägaren (ska nekas):', s)
            mig = f'{url}/rest/v1/members?user_id=eq.{users[1]}&household_id=eq.{ha}'
            nek = lambda namn, sv: print('NEKAS' if sv[0] >= 400 else '::error::GICK IGENOM', '|', namn, sv[0])
            nek('B gör sig till ägare', call('PATCH', mig, {'role': 'owner'}, B))
            nek('B byter familj direkt i tabellen', call('PATCH', mig, {'household_id': hb}, B))
            nek('B ändrar vem som skapade familjen', call('PATCH', f'{url}/rest/v1/households?id=eq.{ha}', {'created_by': users[1]}, B))
            nek('B sparar en påminnelse direkt i tabellen', call('POST', f'{url}/rest/v1/reminders', {'user_id': users[1], 'due_at': '2030-01-01T00:00:00Z', 'title': 'x'}, {**B, 'Prefer': 'return=minimal'}))
            nek('B anger en okänd pushserver', call('POST', f'{url}/rest/v1/rpc/claim_push', {'p_endpoint': 'https://example.com/x', 'p_p256dh': 'x', 'p_auth': 'x'}, B))
            # Ett vanligt Tyck till ska fortfarande sparas och ge ett mejl. Provas i en transaktion som alltid avbryts, så inget sparas eller skickas.
            s, r = call('POST', f'{API}/database/query', {'query': """do $$ declare n int; begin
              set local role anon;
              insert into public.feedback (typ, text, epost, plats, version) values ('Test', 'test', '', '', 'test');
              set local role none;
              select count(*) into n from net.http_request_queue where url like '%/feedback-mail';
              raise exception 'TYCKTILL sparas, mejl: %', n;
            end $$"""})
            print('OK' if 'TYCKTILL sparas, mejl: 1' in str(r) else '::error::FEL', '| vanligt Tyck till sparas och ger ett mejl', s, '' if 'TYCKTILL' in str(r) else str(r)[:300])
            nek('Tyck till med eget datum', call('POST', f'{url}/rest/v1/feedback', {'typ': 'Test', 'text': 'test', 'created_at': '2020-01-01T00:00:00Z'}, {'apikey': PUB, 'Authorization': f'Bearer {PUB}', 'Prefer': 'return=minimal'}))
            s, _ = call('PATCH', mig, {'name': 'Bo'}, {**B, 'Prefer': 'return=minimal'}); print('B sparar sitt namn:', s)
            s, _ = call('POST', f'{url}/rest/v1/rpc/claim_push', {'p_endpoint': 'https://fcm.googleapis.com/fcm/send/minp-test', 'p_p256dh': 'x', 'p_auth': 'x'}, B); print('B slår på push:', s)
            s, _ = call('DELETE', f'{url}/rest/v1/push_subs?endpoint=eq.https%3A%2F%2Ffcm.googleapis.com%2Ffcm%2Fsend%2Fminp-test', None, B); print('B stänger av push:', s)
            s, _ = call('POST', f'{url}/rest/v1/rpc/remove_member', {'p_user': users[1]}, A); print('A tar bort B:', s)
            nek('B går med igen med den gamla koden', call('POST', f'{url}/rest/v1/rpc/join_household', {'p_code': code}, B))
            s, v = call('GET', f'{url}/rest/v1/vehicles?select=reg&household_id=eq.{ha}', None, B); print('B ser A:s bilar efteråt (ska vara []):', v)
            s, code = call('POST', f'{url}/rest/v1/rpc/create_invite', {}, A); print('Ny kod:', s, len(str(code)))
            s, hj = call('POST', f'{url}/rest/v1/rpc/join_household', {'p_code': code}, B); print('B går med igen:', s, hj == ha)
            s, r = call('POST', f'{url}/rest/v1/rpc/revoke_invite', {'p_code': code}, A); print('Inbjudan borttagen:', s)
            s, m = call('GET', f'{url}/rest/v1/members?select=role', None, B); print('Medlemmar:', m)
            s, r = call('POST', f'{url}/rest/v1/rpc/request_welcome', {}, A); print('Välkomstmejl begärt:', s, r)
            s, r = call('POST', f'{url}/rest/v1/rpc/delete_me', {}, B); print('B raderar sitt konto:', s); users.remove(users[1]) if s < 300 else None
            s, m = call('GET', f'{url}/rest/v1/members?select=role', None, A); print('Kvar i familjen:', m)
        except AssertionError as e:
            print('Kontotest misslyckades:', e)
        finally:
            for uid in users:
                call('DELETE', f'{url}/auth/v1/admin/users/{uid}', None, adm)
            print('Testanvändare borttagna')
