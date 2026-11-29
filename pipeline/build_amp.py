import json,re,sys,datetime
TODAY=datetime.date.today().isoformat()
f=json.load(open(sys.argv[1]))['features'];out=[]
END=r'\.(?=\s+[A-ZÅÄÖ]|\s*$)'
def kl(z): return re.sub(r'klockan\s+(\d\d)\.(\d\d)\s*-\s*(\d\d)\.(\d\d)',r'kl \1.\2–\3.\4',z)
def simp(z):
    z=kl(z)
    for a,b in [('under tiden ',''),('vardagar utom vardag före sön- och helgdag, vardag före sön- och helgdag och sön- och helgdag','alla dagar'),('vardag utom vardag före sön- och helgdag, vardag före sön- och helgdag och sön- och helgdag','alla dagar'),('vardagar utom vardag före sön- och helgdag','vardagar utom dag före helgdag'),('vardag utom vardag före sön- och helgdag','vardagar utom dag före helgdag'),('vardag utom dag före sön- och helgdag','vardagar utom dag före helgdag'),('vardag före sön- och helgdag','dag före helgdag'),('sön- och helgdag','sön- och helgdagar'),('helgdagarar','helgdagar')]: z=z.replace(a,b)
    z=re.sub(r'vardagar utom dag före helgdag (kl [\d.–]+), dag före helgdag \1 och sön- och helgdagar \1',r'alla dagar \1',z)
    z=re.sub(r'dag före helgdag (kl [\d.–]+) och sön- och helgdagar \1',r'dag före helgdag och sön- och helgdagar \1',z)
    return z
for x in f:
    p=x['properties'];t=re.sub(r'\s+',' ',p['FORESKRIFTSTEXT'].replace('\xad',''));low=t.lower()
    if 'taxi' in low: k='t'
    elif 'på- eller avstigning' in low or 'på- och avstigning' in low: k='p'
    else: continue
    if p.get('VALID_TO') and p['VALID_TO'][:10]<TODAY: continue
    m=re.search(r'(?:ska|skall) vara (?:ändamålsplats|laddplats) för [^.]*?(?:taxitrafik|avstigning(?: av skolelever)?)\s*(.*?)'+END,t)
    tid=simp(m.group(1).strip()) if m else ''
    o=re.search(r'(Övrig tid.*?)'+END,t);ovr=simp(o.group(1))+'.' if o else ''
    g=x['geometry'];T=g['type'];C=g['coordinates']
    cs=C if T=='LineString' else [c for l in C for c in l] if T=='MultiLineString' else [C]
    out.append([k,[v for c in cs for v in (round(c[0]*1e5),round(c[1]*1e5))],tid,ovr,(p.get('VALID_TO') or '')[:10],p['RDT_URL'],p.get('LOCATION_APPROX') or ''])
json.dump(out,open(sys.argv[2],'w'),ensure_ascii=False,separators=(',',':'))
import collections as Co;print(len(out),Co.Counter(o[0] for o in out));[print(o[0],o[6],'|',o[2],'|',o[3]) for o in out[:8]]
