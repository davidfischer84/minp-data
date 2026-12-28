"""Laddar ner NVDB för ett län (GeoPackage) från Lastkajen. Användning: python get_nvdb.py MAPP [LÄN]

Zip-filerna på Lastkajen är ibland hopblandade av två leveranser (28 dec 2026: åtta län). Innehållsförteckningen i slutet hör då
till en annan leverans än filerna i början, och samma fel kommer tillbaka hur många gånger man än hämtar. Då läses filerna i tur
och ordning från början i stället. Varje fil kontrolleras mot sin egen kontrollsumma, och vägnätet provas innan det används.
Går inte det heller avslutas programmet med kod 3: filen är trasig på Lastkajen och det är ingen idé att hämta den igen."""
import sys, os, zipfile, glob, struct, zlib, sqlite3
sys.path.insert(0, os.path.dirname(__file__))
B = 1 << 20

class Trasig(Exception): pass

def packa_upp(p, d):
    """Vanlig uppackning. Allt läses och kontrolleras innan något räknas som klart."""
    with zipfile.ZipFile(p) as z: z.extractall(d)

def las_framifran(p, d):
    """Läser filerna i zip-filen från början, utan innehållsförteckningen i slutet. Ger en lista med (namn, storlek)."""
    ut = []; pos = 0
    with open(p, 'rb') as f:
        while True:
            f.seek(pos); h = f.read(30)
            if len(h) < 30 or h[:4] != b'PK\x03\x04': return ut
            flag, metod, crc, cs, us, nl, el = struct.unpack('<HH4xIIIHH', h[6:])
            namn = f.read(nl).decode('utf-8' if flag & 0x800 else 'cp437', 'replace'); ex = f.read(el); i = 0
            while i + 4 <= len(ex):   # storlekar över 4 GB står i ett tilläggsfält
                t, n = struct.unpack('<HH', ex[i:i + 4]); x = ex[i + 4:i + 4 + n]; i += 4 + n
                if t == 1:
                    v = list(struct.unpack(f'<{len(x) // 8}Q', x[:len(x) // 8 * 8]))
                    if us == 0xffffffff and v: us = v.pop(0)
                    if cs == 0xffffffff and v: cs = v.pop(0)
            fil = os.path.join(d, os.path.basename(namn.replace('\\', '/'))); start = f.tell(); c = n = last = 0
            if namn.endswith('/'): pos = start + cs; continue
            with open(fil, 'wb') as g:
                if metod == 8:
                    o = zlib.decompressobj(-15)
                    while not o.eof:
                        b = f.read(B)
                        if not b: raise ValueError(f'{namn}: filen tar slut för tidigt')
                        last += len(b); y = o.decompress(b); c = zlib.crc32(y, c); n += len(y); g.write(y)
                    last -= len(o.unused_data)
                elif metod == 0 and not flag & 8:
                    while last < cs:
                        b = f.read(min(B, cs - last))
                        if not b: raise ValueError(f'{namn}: filen tar slut för tidigt')
                        last += len(b); c = zlib.crc32(b, c); n += len(b); g.write(b)
                else: raise ValueError(f'{namn}: okänd packning {metod}')
            pos = start + last
            if flag & 8:   # kontrollsumman står efter filen
                f.seek(pos); x = f.read(24); s = 4 if x[:4] == b'PK\x07\x08' else 0; crc = struct.unpack('<I', x[s:s + 4])[0]
                pos += s + (12 if struct.unpack('<I', x[s + 4:s + 8])[0] == last and x[s + 8:s + 12] == struct.pack('<I', n & 0xffffffff) else 20)
            if c != crc: raise ValueError(f'{namn}: kontrollsumman stämmer inte')
            ut.append((namn, n))

def prova(gpkg):
    """Vägnätet ska gå att läsa och ha rimligt många länkar."""
    c = sqlite3.connect(gpkg)
    try:
        r = c.execute('pragma quick_check(1)').fetchone()[0]
        if r != 'ok': raise ValueError(f'vägnätet är skadat: {r[:120]}')
        n = c.execute('select count(*) from Net_VAG_Link').fetchone()[0]
        if n < 1000: raise ValueError(f'bara {n} väglänkar')
        return n
    finally: c.close()

def hamta(d, lan):
    import lastkajen as lk
    os.makedirs(d, exist_ok=True); tok = lk.login(); pk = [x for x in lk.packages(tok) if x.get('name') == lan][0]; p = os.path.join(d, 'f.zip')
    f = [f for f in lk.files(tok, pk['id']) if f['name'].lower().endswith('geopackage.zip')][0]; lk.download(tok, pk['id'], f['name'], p)
    try: packa_upp(p, d)
    except (zipfile.BadZipFile, zlib.error, EOFError, ValueError, NotImplementedError, OSError) as e:
        print(f'{lan}: zip-filen är trasig ({type(e).__name__}: {str(e)[:140]}), {os.path.getsize(p)} byte,', {k: v for k, v in f.items() if k.lower() not in ('links', 'link')}, file=sys.stderr)
        for x in glob.glob(os.path.join(d, '*')):
            if x != p and os.path.isfile(x): os.remove(x)
        try:
            ut = las_framifran(p, d); print(f'{lan}: läst från början i stället:', ut, file=sys.stderr)
            g = glob.glob(os.path.join(d, '**', '*.gpkg'), recursive=True)
            if not g: raise ValueError('inget vägnät i början av filen')
            print(f'{lan}: {prova(g[0])} väglänkar, filen är hel', file=sys.stderr)
        except (zlib.error, ValueError, sqlite3.Error, struct.error) as e2: raise Trasig(f'{lan}: går inte att läsa från början heller ({str(e2)[:140]})') from e2
    os.remove(p); return glob.glob(os.path.join(d, '**', '*.gpkg'), recursive=True)[0]

if __name__ == '__main__':
    try: print(hamta(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else 'Stockholms län'))
    except Trasig as e: print(e, file=sys.stderr); sys.exit(3)
