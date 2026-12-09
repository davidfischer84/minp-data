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
    m = re.search(r'(?:(\d{1,2})\s+)?' + MRX + r'\s*(?:–|-|till)\s*(?:(\d{1,2})\s+)?' + MRX +
                  r'(?:\s+(\d{1,2})(?::[ae])?\s+(\d{1,2})(?::[ae])?(?![\d:]))?', s)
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

def parse(txt):
    """Tidsfönster för ett tidsbestämt förbud, eller None."""
    if not txt: return None
    t = _clean(txt)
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
            ms = list(TID.finditer(s))
            if len(ms) > 1: return None
            if not ms: continue
            w = _days(s); w.update(_tm(ms[0]))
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
