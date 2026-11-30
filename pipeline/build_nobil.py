import json,sys,html,re
src,dst=sys.argv[1],sys.argv[2]
d=json.load(open(src))
LOC={'Street':'gata','Car park':'parkering/garage','Shopping center':'köpcentrum','Hotel & restaurants':'hotell/restaurang','Gas station':'bensinstation'}
ACC={'Public':'','Visitors':'besökare','By appointment':'efter bokning','Employees':'anställda','Residents':'boende'}
out=[]
for c in d['chargerstations']:
    m=c['csmd']
    if m.get('County_ID')!='01' or m.get('Station_status')!=1: continue
    mt=re.match(r'\(([-\d.]+),([-\d.]+)\)',m['Position'] or '')
    if not mt: continue
    lat,lon=float(mt[1]),float(mt[2])
    st=c['attr']['st']; t=lambda k:html.unescape((st.get(k) or {}).get('trans') or '')
    kw=0;fast=0
    for a in c['attr']['conn'].values():
        cap=(a.get('5') or {}).get('trans') or ''
        n=re.match(r'([\d.,]+)\s*kW',cap)
        if n:
            v=float(n[1].replace(',','.'));kw=max(kw,v)
    addr=(html.unescape(m.get('Street') or '')+' '+(m.get('House_number') or '')).strip()
    out.append([round(lon*1e5),round(lat*1e5),html.unescape(m.get('name') or ''),html.unescape(m.get('Operator') or ''),
        m.get('Number_charging_points') or 0, kw if kw!=int(kw) else int(kw),
        'ja' if t('7')=='Yes' else 'nej' if t('7')=='No' else '',
        ACC.get(t('2'),t('2').lower()), LOC.get(t('3'),''), 0 if t('24')=='No' else 1, addr, html.unescape(m.get('Municipality') or ''), m.get('International_id') or ''])
json.dump(out,open(dst,'w'),ensure_ascii=False,separators=(',',':'))
print(len(out))
