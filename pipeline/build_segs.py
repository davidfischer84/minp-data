"""Bygger segs.json (Stockholms parkeringsregler) från stadens WFS-lager.
Användning: python build_segs.py RAWDIR OUTDIR
"""
import json,re,collections,math,sys
RAW,OUT=sys.argv[1],sys.argv[2]
import os
P=json.load(open(os.path.join(RAW,'tillaten.json')))['features']
S=json.load(open(os.path.join(RAW,'servicedag.json')))['features']
WD={'måndag':0,'tisdag':1,'onsdag':2,'torsdag':3,'fredag':4,'lördag':5,'söndag':6}
MON={'januari':1,'februari':2,'mars':3,'april':4,'maj':5,'juni':6,'juli':7,'augusti':8,'september':9,'oktober':10,'november':11,'december':12}
def lines(g):
    if not g: return []
    return [g['coordinates']] if g['type']=='LineString' else g['coordinates']
def key(coords): return ';'.join(f'{x:.5f},{y:.5f}' for x,y in coords)
streets=[];si={}
def sidx(n):
    n=n or '(okänd gata)'
    if n not in si: si[n]=len(streets);streets.append(n)
    return si[n]
dists=[];di={}
def didx(n):
    n=n or ''
    if n not in di: di[n]=len(dists);dists.append(n)
    return di[n]
infos=[];ii={}
def iidx(n):
    if not n: return -1
    if n not in ii: ii[n]=len(infos);infos.append(n)
    return ii[n]
def taxa(rt):
    if not rt or rt.strip().lower()=='avgiftsfri': return 0
    m=re.match(r'taxa (\d+)',rt); return int(m.group(1)) if m else -1
rates={}
def tmin(v): return None if v is None else (v//100)*60+v%100
seg={}
def get(coords):
    k=key(coords)
    if k not in seg: seg[k]={'c':coords,'svc':set(),'max':set(),'veh':set(),'rate':None,'st':None,'di':None,'cit':set(),'info':set(),'typ':set(),'fwin':set(),'fperm':False,'lwin':set(),'lperm':False,'hasPS':False}
    return seg[k]
DT={'vardag utom vardag före sön- och helgdag':1,'vardag före sön- och helgdag':2,'sön- och helgdag':3,'vardag':4}
for f in S:
    p=f['properties']
    for ln in lines(f['geometry']):
        s=get(ln); s['st']=s['st'] or p.get('STREET_NAME'); s['di']=s['di'] or p.get('CITY_DISTRICT')
        r=taxa(p.get('PARKING_RATE')); rates[r]=p.get('PARKING_RATE')
        if s['rate'] is None: s['rate']=r
        par={'udda veckor':1,'jämna veckor':2}.get(p.get('ODD_EVEN'),0)
        s['svc'].add((WD[p['START_WEEKDAY']],tmin(p['START_TIME']),tmin(p['END_TIME']),p.get('START_MONTH') or 0,p.get('START_DAY') or 0,p.get('END_MONTH') or 0,p.get('END_DAY') or 0,par))
        s['cit'].add(p['CITATION']); s['veh'].add('fordon'); s['hasPS']=True
        if p.get('VF_PLATS_TYP'): s['typ'].add(p['VF_PLATS_TYP'])
rx=re.compile(r'Servicetid (\w+) (\d\d):(\d\d)\s*[–-]\s*(\d\d):(\d\d)(?:\s+(\d+) (\w+)\s*[–-]\s*(\d+) (\w+))?')
for f in P:
    p=f['properties']
    for ln in lines(f['geometry']):
        s=get(ln); s['st']=s['st'] or p.get('STREET_NAME'); s['di']=s['di'] or p.get('CITY_DISTRICT')
        r=taxa(p.get('PARKING_RATE')); rates[r]=p.get('PARKING_RATE')
        if p['VEHICLE'] in ('fordon','personbil'): s['rate']=r if s['rate'] in (None,0) or r>0 else s['rate']
        elif s['rate'] is None: s['rate']=r
        s['veh'].add(p['VEHICLE']); s['cit'].add(p['CITATION']); s['hasPS']=True
        if p.get('VF_PLATS_TYP') and not p['VF_PLATS_TYP'].isdigit(): s['typ'].add(p['VF_PLATS_TYP'])
        oi=p.get('OTHER_INFO')
        if oi: s['info'].add(oi)
        mh=(p.get('MAX_HOURS') or 0)*60+(p.get('MAX_MINUTES') or 0)+(p.get('MAX_DAYS') or 0)*1440
        if mh and p['VEHICLE'] in ('fordon','personbil'):
            s['max'].add((DT.get(p.get('DAY_TYPE'),0),tmin(p.get('START_TIME')) or 0,tmin(p.get('END_TIME')) or 0,mh))

FB=json.load(open(os.path.join(RAW,'forbud.json')))['features']
LZ=json.load(open(os.path.join(RAW,'lastzon.json')))['features']
def win(p):
    return (DT.get(p.get('DAY_TYPE'),0), WD.get(p.get('START_WEEKDAY'),-1), tmin(p.get('START_TIME')) or 0, tmin(p.get('END_TIME')) or 0,
            p.get('START_MONTH') or 0,p.get('START_DAY') or 0,p.get('END_MONTH') or 0,p.get('END_DAY') or 0,{'udda veckor':1,'jämna veckor':2}.get(p.get('ODD_EVEN'),0))
def perm(p): return all(p.get(k) is None for k in ['START_TIME','END_TIME','DAY_TYPE','START_WEEKDAY','START_MONTH'])
nf=nl=0
for f in FB:
    p=f['properties']
    if p['VEHICLE'] not in ('fordon','personbil'): continue
    if p.get('START_WEEKDAY') and not p.get('DAY_TYPE'): continue  # servicetider, finns redan
    for ln in lines(f['geometry']):
        s=get(ln); s['st']=s['st'] or p.get('STREET_NAME'); s['di']=s['di'] or p.get('CITY_DISTRICT'); s['cit'].add(p['CITATION']); nf+=1
        if perm(p): s['fperm']=True
        else: s['fwin'].add(win(p))
for f in LZ:
    p=f['properties']
    if p['VEHICLE']!='fordon': continue
    for ln in lines(f['geometry']):
        s=get(ln); s['st']=s['st'] or p.get('STREET_NAME'); s['di']=s['di'] or p.get('CITY_DISTRICT'); s['cit'].add(p['CITATION']); nl+=1
        if perm(p): s['lperm']=True
        else: s['lwin'].add(win(p))
print('forbud',nf,'lastzon',nl,file=sys.stderr)
# fallback service from OTHER_INFO
fb=0
for s in seg.values():
    if s['svc'] or 'fordon' not in s['veh'] and 'personbil' not in s['veh']: continue
    for oi in s['info']:
        m=rx.search(oi)
        if m and m.group(1) in WD:
            sm=sd=em=ed=0
            if m.group(6) and m.group(7) in MON: sd,sm,ed,em=int(m.group(6)),MON[m.group(7)],int(m.group(8)),MON.get(m.group(9),0)
            s['svc'].add((WD[m.group(1)],int(m.group(2))*60+int(m.group(3)),int(m.group(4))*60+int(m.group(5)) or 1440,sm,sd,em,ed,0)); fb+=1
print('segments',len(seg),'fallback svc',fb, file=sys.stderr)
print(json.dumps(rates,ensure_ascii=False,indent=0), file=sys.stderr)
VEH={'fordon':'','personbil':'','rörelsehindrade':'rörelsehindrade','motorcykel':'motorcykel','cykel':'cykel','beskickningsfordon':'beskickningsfordon','buss':'buss','utryckningsfordon':'utryckningsfordon','moped-klass2':'moped','moped-klass1':'moped','tung lastbil':'lastbil'}
out=[];bystreet=collections.defaultdict(list)
for s in seg.values():
    car='fordon' in s['veh'] or 'personbil' in s['veh']
    kind=0;win=[]
    if s['lperm'] or s['lwin']: kind=2;win=[] if s['lperm'] else sorted(s['lwin'])
    elif s['fperm'] and not car: kind=1;win=[]
    elif s['fwin'] or s['fperm']: kind=1;win=[] if (s['fperm'] and not s['fwin']) else sorted(s['fwin'])
    if kind==1 and s['fperm'] and car and not s['fwin']: kind=0
    if not s['veh']: car=True
    if not car and s['veh']<= {'cykel'} and not kind: continue
    res='' if car or kind else '/'.join(sorted({VEH.get(v,v) for v in s['veh']}))
    c=[(round(x*1e5),round(y*1e5)) for x,y in s['c']]
    flat=[c[0][0],c[0][1]]
    for i in range(1,len(c)): flat+= [c[i][0]-c[i-1][0],c[i][1]-c[i-1][1]]
    cit=sorted(s['cit'])[0].replace('0180 ','') if s['cit'] else ''
    rec=[sidx(s['st']),didx(s['di']),s['rate'] if s['rate'] is not None else -2,res,sorted(s['svc']),sorted(s['max']),cit,[iidx(i) for i in sorted(s['info'])][:3],flat,kind,win,1 if any('boende' in t for t in s['typ']) else 0]
    bystreet[rec[0]].append(len(out)); out.append(rec)
d={'streets':streets,'dists':dists,'infos':infos,'segs':out}

# --- efterbehandling ---
import math
S=d['segs']
K=math.cos(math.radians(59.33))
def pts(r):
    f=r[8];x,y=f[0],f[1];P=[(x,y)]
    for k in range(2,len(f),2):x+=f[k];y+=f[k+1];P.append((x,y))
    return [(px/1e5*111320*K,py/1e5*110540) for px,py in P]
XY=[pts(r) for r in S]
def dseg(p,a,b):
    dx,dy=b[0]-a[0],b[1]-a[1];L=dx*dx+dy*dy;u=0 if not L else max(0,min(1,((p[0]-a[0])*dx+(p[1]-a[1])*dy)/L))
    return math.hypot(a[0]+u*dx-p[0],a[1]+u*dy-p[1])
def dline(p,P): return min(dseg(p,P[i],P[i+1]) for i in range(len(P)-1)) if len(P)>1 else math.hypot(p[0]-P[0][0],p[1]-P[0][1])
def dense(P,step=5):
    out=[P[0]]
    for i in range(len(P)-1):
        a,b=P[i],P[i+1];n=max(1,int(math.hypot(b[0]-a[0],b[1]-a[1])//step))
        out+=[(a[0]+(b[0]-a[0])*k/n,a[1]+(b[1]-a[1])*k/n) for k in range(1,n+1)]
    return out
by=collections.defaultdict(list)
for i,r in enumerate(S): by[r[0]].append(i)
inh=0;drop=set()
for i,r in enumerate(S):
    need_rate=r[2]==-2 and not (r[9]==1 and not r[10])
    if r[3] or (r[4] and not need_rate): continue
    if r[9]==1 and not r[10]: continue
    A=dense(XY[i]);best=None
    for j in by[r[0]]:
        if j==i or S[j][3] or S[j][9] or not (S[j][4] or S[j][2]>=0): continue
        m=max(dline(p,XY[j]) for p in A)
        if m<(15 if r[9] else 4) and (best is None or m<best[0]): best=(m,j)
    if best:
        j=best[1];inh+=1
        if not S[i][4]: S[i][4]=S[j][4]
        if S[i][2]==-2: S[i][2]=S[j][2]
        if not S[i][5]: S[i][5]=S[j][5]
print(file=sys.stderr,*['inherited',inh])
# drop exact-covered duplicates with same rules (keep the longer)
L=lambda P:sum(math.hypot(P[k+1][0]-P[k][0],P[k+1][1]-P[k][1]) for k in range(len(P)-1))
for st,ids in by.items():
    for i in ids:
        if i in drop: continue
        A=dense(XY[i])
        for j in ids:
            if j==i or j in drop or S[j][3]!=S[i][3] or S[j][4]!=S[i][4] or S[j][2]!=S[i][2] or S[j][5]!=S[i][5] or S[j][9]!=S[i][9] or S[j][10]!=S[i][10]: continue
            if L(XY[j])>=L(XY[i]) and max(dline(p,XY[j]) for p in A)<2.5:
                drop.add(i);break
print(file=sys.stderr,*['dropped',len(drop)])
d['segs']=[r for k,r in enumerate(S) if k not in drop]
print(file=sys.stderr,*['left',len(d['segs']),'no svc car',sum(1 for r in d['segs'] if not r[3] and not r[4])])
json.dump(d,open(os.path.join(OUT,'segs.json'),'w'),ensure_ascii=False,separators=(',',':'))
