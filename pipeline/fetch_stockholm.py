"""Hämtar Stockholms stads öppna trafikföreskrifter (WFS) till en mapp.
Användning: python fetch_stockholm.py RAWDIR
Källa: Stockholms stad, öppna data (apigw.stockholm.se). Ingen API-nyckel behövs.
"""
import json, os, sys, time, urllib.parse, urllib.request

WFS = 'https://apigw.stockholm.se/Open/VirtialOpenDataGeoServerDMZ.svc/Rest/api/wfs'
LAYERS = {
    'tillaten.json': ('ltfr:LTFR_P_TILLATEN', None),
    'servicedag.json': ('ltfr:LTFR_SERVICEDAG', None),
    'forbud.json': ('ltfr:LTFR_P_FORBUD', None),
    'lastzon.json': ('ltfr:LTFR_LASTZON', None),
    'andamal.json': ('ltfr:LTFR_FORESKRIFT_GEOM', 'TRAFIKREGEL_ID=27'),
}
PAGE = 5000


def get(params, tries=4):
    url = WFS + '?' + urllib.parse.urlencode(params)
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'MinP-data/1.0 (+https://minp.se)'}), timeout=180) as r:
                return json.loads(r.read().decode('utf-8'))
        except Exception as e:
            print('  försök', i + 1, 'misslyckades:', e, file=sys.stderr)
            time.sleep(10 * (i + 1))
    raise SystemExit('Kunde inte hämta ' + params.get('typeNames', params.get('typeName', '')))


def fix_order(features):
    """Säkerställ ordningen lon,lat (Stockholm: lon ~18, lat ~59)."""
    def first(c):
        while isinstance(c, list) and c and isinstance(c[0], list):
            c = c[0]
        return c
    def swap(c):
        if isinstance(c, list) and c and isinstance(c[0], (int, float)):
            return [c[1], c[0]] + c[2:]
        return [swap(x) for x in c]
    for f in features:
        g = f.get('geometry')
        if not g:
            continue
        p = first(g['coordinates'])
        if p and p[0] > 50 and p[1] < 30:
            g['coordinates'] = swap(g['coordinates'])
    return features


def fetch(layer, cql):
    base = {'service': 'WFS', 'version': '2.0.0', 'request': 'GetFeature', 'typeNames': layer,
            'outputFormat': 'application/json', 'srsName': 'EPSG:4326', 'count': PAGE}
    if cql:
        base['CQL_FILTER'] = cql
    feats, start = [], 0
    while True:
        d = get(dict(base, startIndex=start))
        page = d.get('features', [])
        feats += page
        total = d.get('numberMatched') or d.get('totalFeatures')
        if len(page) < PAGE or (isinstance(total, int) and len(feats) >= total):
            break
        start += PAGE
    return fix_order(feats)


if __name__ == '__main__':
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    counts = {}
    for fn, (layer, cql) in LAYERS.items():
        print('Hämtar', layer, file=sys.stderr)
        feats = fetch(layer, cql)
        if not feats:
            raise SystemExit('Tomt svar för ' + layer)
        json.dump({'type': 'FeatureCollection', 'features': feats}, open(os.path.join(out, fn), 'w'), ensure_ascii=False)
        counts[fn] = len(feats)
        print(' ', len(feats), 'objekt', file=sys.stderr)
    json.dump(counts, open(os.path.join(out, 'counts.json'), 'w'))
