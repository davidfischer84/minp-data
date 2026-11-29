"""Tolkar RDT-svar (GI/FI-format) till enkla Python-strukturer."""
import re, xml.etree.ElementTree as ET
def tn(u): return u.split(';')[2] if u and u.count(';') >= 2 else u
def val(e):
    out = []
    for c in e:
        tag = c.tag
        if tag == 'FI_ThematicAttributeValue':
            v = c.find('value')
            if v is not None and len(v):
                x = v[0]; out.append((x.tag, x.text))
        elif tag == 'FI_StructuredAttributeValue':
            out.append(('S', [(tn(m.find('typeOf').get('uuidref')), val(m.find('values'))) for m in c.findall('members')]))
        elif tag == 'NW_ExtentAttributeValue':
            for le in c.iter('NW_LineExtent'):
                li = le.find('locationInstance').get('uuidref')
                s = le.find('startPosition/NW_LinkPositionRelDist/relativeDistance'); e2 = le.find('endPosition/NW_LinkPositionRelDist/relativeDistance')
                out.append(('LINE', (li, float(s.text), float(e2.text))))
            for pe in c.iter('NW_PointExtent'):
                li = pe.find('.//locationInstance'); r = pe.find('.//relativeDistance')
                out.append(('POINT', (li.get('uuidref') if li is not None else None, float(r.text) if r is not None else None)))
        else:
            out.append((tag, ET.tostring(c, encoding='unicode')[:300]))
    return out
def features(xml):
    root = ET.fromstring(xml.encode('utf-8'))
    feats = {}
    for f in root.iter():
        if not f.tag.startswith('FI_ChangedFeature'): continue
        d = {'uuid': f.get('uuid'), 'type': tn(f.find('typeOf').get('uuidref')), 'attrs': [], 'assoc': [], 'valid': None}
        tv = f.find('timeVersions')
        holder = tv if tv is not None else f
        if tv is not None:
            b = tv.find('validity/begin/position/date8601'); en = tv.find('validity/end/position/date8601')
            d['valid'] = (b.text if b is not None else None, en.text if en is not None else None)
        for pr in holder.findall('properties'):
            for ai in pr:
                t = tn(ai.find('typeOf').get('uuidref'))
                if ai.tag == 'FI_AssociationInstance':
                    d['assoc'].append((t, ai.find('associationTo').get('idref')[3:]))
                else:
                    d['attrs'].append((t, val(ai.find('values'))))
        feats[d['uuid']] = d
    return feats
def iter_parts(raw):
    for m in re.finditer(r'(<\?xml.*?</GI>)', raw, re.S):
        yield m.group(1)
