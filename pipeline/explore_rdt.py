import sys, os, re, urllib.request
out = sys.argv[1]
H = {'User-Agent': 'Mozilla/5.0 MinP/1.0'}
def get(url, fn=None, data=None, headers=None, keep=True):
    try:
        req = urllib.request.Request(url, data=data, headers=dict(H, **(headers or {})))
        with urllib.request.urlopen(req, timeout=60) as r:
            b = r.read(); code = r.status; final = r.geturl()
    except Exception as e:
        b = e.read() if hasattr(e, 'read') else b''; code = getattr(e, 'code', repr(e)); final = url
    line = f'{code}\t{len(b)}\t{url}\t-> {final}\t{b[:120]!r}\n'
    open(os.path.join(out, 'probe.tsv'), 'a').write(line)
    if fn and keep: open(os.path.join(out, fn), 'wb').write(b)
    return b
base = 'https://rdt.transportstyrelsen.se'
paths = ['/rdtws/ExternalWebService.asmx', '/rdt/rdtws/ExternalWebService.asmx', '/RdtWs/ExternalWebService.asmx',
         '/rdtws/ExternalWebService.asmx?WSDL', '/rdt/rdtws/ExternalWebService.asmx?WSDL', '/ExternalWebService.asmx',
         '/rdtws/', '/rdt/ws/ExternalWebService.asmx', '/rdtexternal/ExternalWebService.asmx', '/rdt/ExternalWebService.asmx?op=HamtaForeteelser',
         '/rdtws/ExternalWebService.asmx?op=HamtaForeteelser']
for p in paths: get(base + p, re.sub(r'\W', '_', p)[:60] + '.txt')
html = get(base + '/rdt/defaultstfs.aspx', 'defaultstfs.html').decode('utf-8', 'replace')
links = sorted(set(re.findall(r'href="([^"#]+)"', html)))
open(os.path.join(out, 'links.txt'), 'w').write('\n'.join(links))
for l in links:
    if l.lower().endswith('.aspx') and 'http' not in l:
        u = base + '/rdt/' + l.lstrip('/') if not l.startswith('/') else base + l
        get(u, 'page_' + re.sub(r'\W', '_', l)[:50] + '.html')
