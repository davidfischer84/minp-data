import sys, os, subprocess, urllib.request, ssl
out = sys.argv[1]
def get(url, fn, data=None, headers=None):
    try:
        req = urllib.request.Request(url, data=data, headers=headers or {'User-Agent': 'MinP/1.0'})
        with urllib.request.urlopen(req, timeout=120) as r:
            b = r.read()
        open(os.path.join(out, fn), 'wb').write(b)
        print('OK', url, len(b))
    except Exception as e:
        open(os.path.join(out, fn + '.err'), 'w').write(repr(e) + '\n' + (e.read().decode('utf-8', 'replace')[:20000] if hasattr(e, 'read') else ''))
        print('ERR', url, e)
for base in ['https://rdt.transportstyrelsen.se/rdt', 'https://rdt.transportstyrelsen.se']:
    tag = base.rstrip('/').split('/')[-1]
    get(base + '/ExternalWebService.asmx?WSDL', f'wsdl_{tag}.xml')
    get(base + '/ExternalWebService.asmx', f'asmx_{tag}.html')
get('https://www.transportstyrelsen.se/globalassets/global/publikationer-och-rapporter/vag/rdt/rdt---formatspecifikation-for-xml-2021-03-29.pdf', 'format.pdf')
get('https://www.transportstyrelsen.se/globalassets/global/publikationer-och-rapporter/vag/rdt/rdt_externt_webservice_interface.pdf', 'ws.pdf')
for f in ['format.pdf', 'ws.pdf']:
    p = os.path.join(out, f)
    if os.path.exists(p):
        subprocess.run(['pdftotext', '-layout', p, p[:-4] + '.txt'])
        os.remove(p)
