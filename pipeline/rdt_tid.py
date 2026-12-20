"""Tolkar tider ur föreskriftstexten när RDT-strukturen inte gav något tidsfönster.

Används för förbud (stanna/parkera) som bara gäller vissa tider, och för att ersätta
ordningsdagskoder (od) med något appen kan räkna med.

Fönsterformat (samma som build_kom.window):
  f, t  minuter efter midnatt (t = slut)
  d     veckodagar 1=mån..7=sön
  ds    dagslag: 7 = vardag (ej sön/helgdag), 5 = vardag utom dag före sön/helgdag, 16 = dag före sön/helgdag,
  sh    1 = bara sön- och helgdagar (d=[7] för äldre appversioner, som då missar helgdagar)
  m     [frånmånad, tillmånad]
  dd    [startdag, slutdag] i start- respektive slutmånaden (bara med m)
  par   1 udda datum, 2 jämna datum, 3 udda veckor, 4 jämna veckor
  nth   [n, veckodag] n:e veckodagen i månaden; hf=1 betyder helgfria
  md    dag i månaden

Hellre ingen tolkning än en gissning: okända ord om datum, helgdagar, fordonsslag
eller undantag gör att texten lämnas otolkad (appen visar då ”förbud vissa tider, läs skylten”).
"""
import re

DAG = {'måndag': 1, 'tisdag': 2, 'onsdag': 3, 'torsdag': 4, 'fredag': 5, 'lördag': 6, 'söndag': 7}
MAN = {'januari': 1, 'februari': 2, 'mars': 3, 'april': 4, 'maj': 5, 'juni': 6, 'juli': 7,
       'augusti': 8, 'september': 9, 'oktober': 10, 'november': 11, 'december': 12}
DRX = r'\b(måndag|tisdag|onsdag|torsdag|fredag|lördag|söndag)(?:ar|en|arna)?\b'
MRX = r'\b(januari|februari|mars|april|maj|juni|juli|augusti|september|oktober|november|december)\b'
TID = re.compile(r'(?:\bkl(?:ockan)?\.?\s*|\bmellan\s+kl\.?\s*|(?<![\d.:]))(\d{1,2})[.:](\d{2})\s*(?:–|-|till)\s*(?:kl\.?\s*)?(\d{1,2})[.:](\d{2})', re.I)
# Fordonsslag och sådant som gör att förbudet inte gäller alla bilar, eller undantag vi inte kan räkna med.
SKIP = re.compile(r'lastbil|buss|husvagn|husbil|släp|totalvikt|tung[at]? |motorcykel|moped|terrängfordon|'
                  r'utom\s+(?:kl|för|fordon|när|med|under)|övrig tid|skoldag|lovdag|helgdagsafton|'
                  r'avgift|\d+\s*(?:tim|min|dygn)\b|midsommar|\bjul\b|nyår|påsk|\d{4}-\d{2}-\d{2}|arbetsfordon|tillstånd|dispens', re.I)

def _sentences(t):
    return [s for s in re.split(r'(?<=[.;])\s+', t) if s.strip()]

def _days(s):
    s = s.lower()
    w = {}
    if re.search(r'sön- och helgdag', re.sub(r'före sön- och helgdag(?:ar)?', '', s)): w['d'] = [7]; w['sh'] = 1
    elif re.search(r'vardag(?:ar)?\s+(?:utom|ej)\s+(?:vardag(?:ar)?\s+|dag(?:ar)?\s+)?före\s+sön', s): w['ds'] = 5
    elif re.search(r'(?:vardag(?:ar)?\s+|dag(?:ar)?\s+)före\s+sön', s): w['ds'] = 16
    elif re.search(r'\bvardag(?:ar)?\b', s): w['ds'] = 7
    rng = re.search(DRX + r'\s*(?:–|-|till)\s*' + DRX, s)
    if rng:
        a, b = DAG[rng.group(1)], DAG[rng.group(2)]
        w['d'] = list(range(a, b + 1)) if a <= b else list(range(a, 8)) + list(range(1, b + 1))
    else:
        ds = sorted({DAG[x] for x in re.findall(r'(?<!:[ae] )(?<!helgfria )' + DRX, s)})
        nth = re.search(r'(\d)\s*:\s*[ae]\s+(helgfria\s+)?' + DRX + r'\s+i\s+månaden', s)
        md = re.search(r'(\d{1,2})\s*:\s*[ae]\s+dagen\s+i\s+månaden', s)
        if nth:
            w['nth'] = [int(nth.group(1)), DAG[nth.group(3)]]
            if nth.group(2): w['hf'] = 1
            ds = [x for x in ds if x != DAG[nth.group(3)]]
        elif md: w['md'] = int(md.group(1))
        if ds: w['d'] = ds
    if re.search(r'udda\s+datum', s): w['par'] = 1
    elif re.search(r'jämna\s+datum', s): w['par'] = 2
    elif re.search(r'udda\s+veck', s): w['par'] = 3
    elif re.search(r'jämna\s+veck', s): w['par'] = 4
    m = re.search(r'(?:(\d{1,2})\s+)?' + MRX + r'\s*(?:–|-|till|och)\s*(?:(\d{1,2})\s+)?' + MRX +
                  r'(?:\s+(\d{1,2})(?::[ae])?\s+(\d{1,2})(?::[ae])?(?![\d:]))?', s)
    # ”och” mellan två månader är ett intervall bara med dagar på båda sidor (”15 oktober och 15 april”), annars en uppräkning.
    if m and re.search(r'\soch\s', m.group(0)) and not (m.group(1) and m.group(3)): m = None
    one = re.search(r'(\d{1,2})\s*:\s*[ae]\s+' + MRX, s)
    if not m and one and 1 <= int(one.group(1)) <= 31:
        mm = MAN[one.group(2)]; w['m'] = [mm, mm]; w['dd'] = [int(one.group(1))] * 2
    if m:
        w['m'] = [MAN[m.group(2)], MAN[m.group(4)]]
        # Dagar: ”1 oktober till 31 maj”, eller som RDT skriver det ”november–maj 15 1” (slutdag först, sedan startdag).
        a, b = (m.group(1), m.group(3)) if m.group(1) and m.group(3) else (m.group(6), m.group(5))
        if a and b and 1 <= int(a) <= 31 and 1 <= int(b) <= 31: w['dd'] = [int(a), int(b)]
    return w

def _clean(t):
    t = re.sub(r'\s+', ' ', t)
    # Diarienummer och lagrumshänvisningar
    t = re.sub(r'\b\d;\d{4} ?\d{2,5} ?\d{4}\b|\(\d{4} ?\d{4}:\d+\)|\d{4}:\d+', ' ', t)
    return t

INV = [r'övrig tid får (?:fordon )?inte (?:stannas eller )?parkeras\.*',
       r'parkering (?:är )?(?:dock )?tillåten(?: mot avgift)?(?: under)?',
       r'(?<=parkering )(?=kl[^.]*?tillåten)']

def parse2(txt, forbid=''):
    """(tidsfönster, omvänd) för ett tidsbestämt förbud, eller (None, False).
    Omvänd = förbudet gäller UTANFÖR fönstren (”Kl 07.30–08.30 … Övrig tid får fordon inte parkeras”,
    ”Parkering är dock tillåten mot avgift under torsdag kl 07–19 …”)."""
    if not txt: return None, False
    t = _clean(txt)
    t = re.sub(r'tillåtelsen ger inte rätt[^.]*\.?|förbudet ger inte rätt[^.]*\.?|föreskriften innebär inte tillåtelse[^.]*\.?', ' ', t, flags=re.I)
    # Göteborgs rubrik ”avgiftsbelagd parkering lokala trafikföreskrifter” säger inget om förbudstiden.
    t = re.sub(r'(?:avgiftsbelagd parkering|parkeringsavgifter)\s+lokala trafikföreskrifter', ' ', t, flags=re.I)
    # Undantag för buss eller lastbil (”Buss i linjetrafik inte”, ”Lastbil vid på- och avlastning inte”) gäller inte personbilar.
    t = re.sub(r'\b(?:buss|lastbil)\b[^.]{0,60}?\binte\b[^.]*\.?', ' ', t, flags=re.I)
    inv = False
    if re.search(INV[0], t, re.I):
        # ”Kl 15–18 … fordon stannas eller parkeras. Övrig tid får fordon inte parkeras”: stoppförbud vissa tider,
        # parkeringsförbud resten av tiden = parkering är aldrig tillåten.
        if re.search(r'stann', forbid or '', re.I): return [{'f': 0, 't': 1439}], False
        return None, False
    elif re.search(r'parkering (?:är )?(?:dock )?tillåten', t, re.I) or re.search(r'parkering kl \d[^\n]{0,80}?tillåten', t, re.I):
        inv = True
        # Bara meningen med tillåtelsen får ha tider/dagar; har övriga meningar egna tider vet vi inte hur de hänger ihop.
        ss = _sentences(t)
        if any(TID.search(x) or re.search(DRX + r'|vardag|udda|jämn|datum', x, re.I) for x in ss if not re.search(r'tillåten', x, re.I)): return None, False
        t = ' '.join(x for x in ss if re.search(r'tillåten', x, re.I))
        t = re.sub(r'(?:är )?(?:dock )?tillåten(?: avgift| mot avgift)?(?: under)?', ' ', t, flags=re.I)
        # Avgiften gäller den tillåtna tiden: ”Avgift enligt taxa 2, 2 § allmänna föreskrifter taxor.”
        t = re.sub(r'avgift enligt taxa[^.]*\.?|\d(?:, \d)* § allmänna föreskrifter taxor\.?', ' ', t, flags=re.I)
        # Resten av texten får inte ha egna tider eller dagar (då vet vi inte hur de hänger ihop).
        rest = re.split(r'\bparkering\b', t, flags=re.I)[0]
        if TID.search(rest) or re.search(DRX + r'|vardag|udda|jämn|datum', rest, re.I): return None, False
    w = parse(t, cleaned=True)
    # Omvända regler med n:e veckodag eller datum (”Parkering kl 08–18 4:e tisdagen i månaden tillåten”) är troligen
    # en städdag där texten blivit fel – hellre ”läs skylten” än ett nej nästan jämt.
    if w and inv and any(k in x for x in w for k in ('nth', 'md', 'dd', 'm')): return None, False
    return (w, inv) if w else (None, False)

def parse(txt, cleaned=False):
    """Tidsfönster för ett tidsbestämt förbud, eller None."""
    if not txt: return None
    t = txt if cleaned else _clean(txt)
    # ”Övrig tid är parkering tillåten / får fordon parkeras (mot avgift)” beskriver bara tiden utanför förbudet.
    t = re.sub(r'övrig tid (?:är parkering tillåten|får fordon parkeras(?: endast)?(?: mot avgift)?)\.*', ' ', t, flags=re.I)
    if SKIP.search(t): return None
    # ”Parkering kl … tillåten” betyder att tiden är en tillåtelse, inte ett förbud.
    if re.search(r'\btillåten\b|\btillåtelse', t, re.I): return None
    sh = re.sub(r'före sön- och helgdag(?:ar)?', '', t, flags=re.I)
    if re.search(r'sön- och helgdag', sh, re.I):
        # Bara sön- och helgdagar (ds 99), och då får inga andra dagar nämnas.
        if re.search(r'vardag|' + DRX, sh, re.I) or len({m.group(0) for m in TID.finditer(t)}) != 1: return None
    # Enstaka datum (”kl 08.00–12.00 10:e december”) går bra om det bara är ett; flera lösa datum gör det inte.
    lone = re.findall(r'(\d{1,2})\s*:\s*[ae]\s+' + MRX, t, re.I)
    if lone and not re.search(MRX + r'\s*(?:–|-|till)', t, re.I) and len(set(lone)) > 1: return None
    if re.search(r'\bnatten\b|\bnatt\b', t, re.I) and not TID.search(t): return None
    times = list(TID.finditer(t))
    if not times:
        # Förbud hela dygnet under en del av året, t.ex. ”Oktober–maj 1:a 1:a”.
        w = _days(t)
        # Även ”Jämna veckor”, ”Udda datum” eller ”Onsdag” utan klockslag = hela dygnet.
        if w and set(w) <= {'m', 'dd', 'par', 'd'} and not (set(w) == {'d'} and len(w['d']) > 5): return [dict(w, f=0, t=1439)]
        return None
    if len({m.group(0) for m in times}) == 1:
        tm = times[0]
        w = _days(t)
        # Veckodagar/månader på andra ställen än i förbudets mening räknas bara om texten är kort.
    else:
        # Flera olika tider: varje mening ska ha högst en tid.
        out = []
        for s in _sentences(t):
            parts = [s]
            if len(list(TID.finditer(s))) > 1: parts = re.split(r'(?<!-)\s+och\s+|,\s+(?=\S)', s)
            for s2 in parts:
                ms = list(TID.finditer(s2))
                if len(ms) > 1: return None
                if not ms: continue
                w = _days(s2); w.update(_tm(ms[0]))
                if w.get('f') is None: return None
                out.append(w)
        return out or None
    w.update(_tm(tm))
    return [w] if w.get('f') is not None else None

def _tm(m):
    a, b, c, d = (int(x) for x in m.groups())
    if a > 24 or c > 24 or b > 59 or d > 59: return {'f': None}
    f, t = a * 60 + b, c * 60 + d
    if t == 1440: t = 1439
    if f == t: return {'f': None}
    return {'f': f, 't': t}

# Ordningsdagskoder: lägg till nth/md när texten säger vilken dag det är (od behålls så att äldre appversioner fungerar som förut).
def od_fix(w, txt):
    if 'od' not in w: return w
    t = _clean(txt or '')
    nth = {(int(a), bool(h), DAG[d]) for a, h, d in re.findall(r'(\d)\s*:\s*[ae]\s+(helgfria\s+)?' + DRX + r'\s+i\s+månaden', t.lower())}
    md = {int(a) for a in re.findall(r'(\d{1,2})\s*:\s*[ae]\s+dagen\s+i\s+månaden', t.lower())}
    if len(nth) == 1 and not md:
        n, hf, d = nth.pop(); w = dict(w); w['nth'] = [n, d]
        if hf: w['hf'] = 1
    elif len(md) == 1 and not nth:
        w = dict(w); w['md'] = md.pop()
    return w

VEH = re.compile(r'^\s*(?:får inte\s+)?(tung lastbil|lastbil|motordrivet fordon med tillkopplad släpvagn|fordon med en totalvikt över [\d,]+ ton)\b'
                 r'|(?<!fordon )\b(tung lastbil|lastbil)\s+(?:stannas eller\s+)?parkeras', re.I)

def vehicle(txt):
    """Förbud som bara gäller tunga fordon/lastbil/släp (inte personbil): kort etikett, annars None."""
    m = VEH.search(_clean(txt or ''))
    if not m: return None
    v = (m.group(1) or m.group(2)).lower()
    if 'släpvagn' in v: return 'fordon med släpvagn'
    if 'totalvikt' in v: return v.replace('fordon med en ', 'fordon med ')
    return v
