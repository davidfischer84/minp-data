"""Läser RDT:s datakatalog: namn -> kodlista (enum) och frasmallar."""
import re, xml.etree.ElementTree as ET
def load(xml_text):
    root = ET.fromstring(xml_text.encode('utf-8'))
    domains = {}   # id -> {code: description}
    defs = {}      # name -> definition
    for e in root.iter():
        i = e.get('id')
        if i and e.tag.endswith('EnumeratedValueDomain') or (i and e.find('validValues') is not None):
            vals = {}
            for vv in e.iter('FT_ValidEnumeration'):
                c = vv.findtext('code'); d = vv.findtext('description')
                if c is not None: vals[c] = d
            if vals: domains[i] = vals
    member_dom = {}  # member/attribute name -> domain id
    for e in root.iter():
        u = e.get('uuid'); d = e.find('domain')
        n = u.split(';')[2] if u and u.count(';') >= 2 else e.findtext('name')
        if n and d is not None: member_dom[n] = d.get('idref')
        nc = e.findtext('nameOrCode'); df = e.findtext('definition')
        if nc and df: defs[nc] = df
    enums = {n: domains[d] for n, d in member_dom.items() if d in domains}
    order = {}
    for e in root.iter():
        ms = [m.get('uuid') for m in list(e.findall('members')) + list(e.findall('attributeTypes')) if m.get('uuid')]
        for i, u in enumerate(ms):
            n = u.split(';')[2]
            order[n] = i
    return enums, defs, order
