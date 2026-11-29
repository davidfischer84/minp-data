"""Hämtar filer från Trafikverkets Lastkajen (kräver gratis konto, uppgifter via miljövariabler)."""
import json, os, urllib.parse, urllib.request
API = 'https://lastkajen.trafikverket.se/api'

def _req(url, token=None, data=None, timeout=120):
    h = {'User-Agent': 'MinP/1.0 (+https://minp.se)', 'Accept': 'application/json'}
    if token: h['Authorization'] = 'Bearer ' + token
    if data is not None:
        data = json.dumps(data).encode(); h['Content-Type'] = 'application/json'
    return urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=timeout)

def login():
    with _req(API + '/Identity/Login', data={'UserName': os.environ['LASTKAJEN_USER'], 'Password': os.environ['LASTKAJEN_PASS']}) as r:
        return json.load(r)['access_token']

def packages(tok):
    with _req(API + '/DataPackage/GetPublishedDataPackages', tok) as r:
        return json.load(r)

def files(tok, pid):
    with _req(API + '/DataPackage/GetDataPackageFiles?' + urllib.parse.urlencode({'Id': pid}), tok) as r:
        return json.load(r)

def download(tok, pid, name, dest):
    with _req(API + '/file/GetDataPackageDownloadToken?' + urllib.parse.urlencode({'id': pid, 'fileName': name}), tok) as r:
        dl = json.load(r)
    with _req(API + '/File/GetDataPackageFile?' + urllib.parse.urlencode({'token': dl}), timeout=3600) as r, open(dest, 'wb') as f:
        while True:
            b = r.read(1 << 20)
            if not b: break
            f.write(b)
    return dest
