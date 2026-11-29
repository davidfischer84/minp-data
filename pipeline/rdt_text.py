"""Gör om RDT-fraser till läsbar svenska (förenklad) och plockar ut tider."""
def _dec(name, kind, v, E):
    if kind in ('number', 'string') and v is not None and name in E and str(v).split('.')[0] in E[name]:
        return E[name][str(v).split('.')[0]]
    return v
ORDER = {}
def render(attrs, E, name=None):
    """attrs: lista av (namn, värden) eller värdelista. Returnerar text."""
    parts = []
    for t, x in attrs:
        if t == 'S':
            sub = {}
            for n, vals in x:
                sub.setdefault(n, []).append(render(vals, E, n))
            keys = sorted(sub, key=lambda k: ORDER.get(k, 99))
            k1 = [k for k in keys if k.endswith('KLOCKSLAG1')]; k2 = [k for k in keys if k.endswith('KLOCKSLAG2')]
            if k1:
                s = 'kl ' + sub[k1[0]][0] + ('–' + sub[k2[0]][0] if k2 else '')
                parts.append(s); keys = [k for k in keys if k not in k1 + k2]
            m1 = [k for k in keys if k.endswith('MÅNAD1') or k.endswith('DATUM1') or k.endswith('VECKODAG1')]
            m2 = [k for k in keys if k.endswith('MÅNAD2') or k.endswith('DATUM2') or k.endswith('VECKODAG2')]
            if m1 and m2:
                parts.append(sub[m1[0]][0] + '–' + sub[m2[0]][0]); keys = [k for k in keys if k not in m1 + m2]
            for k in keys:
                for s in sub[k]:
                    if s: parts.append(s)
        elif t in ('LINE', 'POINT'):
            continue
        else:
            d = _dec(name, t, x, E)
            if d not in (None, ''): parts.append(str(d))
    return ' '.join(p for p in parts if p).replace('  ', ' ').strip()
def mall_text(feature, E):
    out = []
    for n, vals in sorted(feature['attrs'], key=lambda a: ORDER.get(a[0], 99)):
        if 'NW_' in n or n.endswith('Geometri') or n.endswith('GM_Object'): continue
        s = render(vals, E, n)
        if s: out.append(s[0].upper() + s[1:])
    return '. '.join(out) + ('.' if out else '')
