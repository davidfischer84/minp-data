"""Låter gatusträckorna i Stockholm behålla sina nummer mellan uppdateringarna.

Appen sparar en parkering med sträckans nummer, alltså dess plats i segs.json. Stadens data kommer i en ny
ordning varje dag, så utan det här steget pekar en sparad parkering på en helt annan gata efter nästa uppdatering.
Innehållet är detsamma, bara ordningen ändras. En sträcka som har bytt regler eller form behåller sitt nummer om
den ligger på samma gata och ungefär samma plats.

Användning: python behall_nummer.py FORRA_SEGS NYA_SEGS     (skriver om NYA_SEGS)
Saknas den förra filen eller går något fel lämnas den nya filen orörd.
"""
import collections, json, math, os, sys

NARA = 40  # meter: så långt får en ändrad sträckas mitt ha flyttat sig


def beskriv(d):
    """(hela posten, gata+slag+form, form, gata+slag, mittpunkt i meter) för varje sträcka, med namn i stället för index.
    Gatunamnen jämförs utan stora och små bokstäver, för staden skriver samma gata på flera sätt (Hammarby Allé/allé)."""
    ut = []
    for r in d['segs']:
        gata, slag, form = d['streets'][r[0]].casefold(), (r[9], r[3]), tuple(r[8])
        x, y, xs, ys = r[8][0], r[8][1], [r[8][0]], [r[8][1]]
        for k in range(2, len(r[8]), 2):
            x += r[8][k]; y += r[8][k + 1]; xs.append(x); ys.append(y)
        mitt = (sum(xs) / len(xs) / 1e5 * 111320 * math.cos(math.radians(59.33)), sum(ys) / len(ys) / 1e5 * 110540)
        hela = json.dumps([gata, d['dists'][r[1]], r[2:7], [d['infos'][i] for i in r[7] if i >= 0], r[8:]], ensure_ascii=False)
        ut.append((hela, (gata, slag, form), form, (gata, slag), mitt))
    return ut


def ordna(forra, nya):
    F, N = beskriv(forra), beskriv(nya)
    nummer = [None] * len(N)      # ny sträcka -> förra numret
    kvar = set(range(len(F)))
    for niva in (0, 1, 2):        # först exakt samma post, sedan samma form med ändrade regler, namn eller slag
        lediga = collections.defaultdict(collections.deque)
        for i in sorted(kvar):
            lediga[F[i][niva]].append(i)
        for n, b in enumerate(N):
            if nummer[n] is None and lediga[b[niva]]:
                nummer[n] = lediga[b[niva]].popleft(); kvar.discard(nummer[n])
    grupp = collections.defaultdict(list)
    for i in kvar:
        grupp[F[i][3]].append(i)
    par = sorted((math.dist(b[4], F[i][4]), n, i) for n, b in enumerate(N) if nummer[n] is None for i in grupp[b[3]])
    for d, n, i in par:           # samma gata, ändrad form: närmaste först
        if d <= NARA and nummer[n] is None and i in kvar:
            nummer[n] = i; kvar.discard(i)
    plats = [None] * len(N)
    for n, i in enumerate(nummer):
        if i is not None and i < len(N):
            plats[i] = n
    rest = iter([n for n, i in enumerate(nummer) if i is None or i >= len(N)])
    plats = [n if n is not None else next(rest) for n in plats]
    assert sorted(plats) == list(range(len(N))), 'någon sträcka saknas eller är dubbel'
    behallna = sum(1 for i, n in enumerate(plats) if nummer[n] == i)
    return [nya['segs'][n] for n in plats], behallna


if __name__ == '__main__':
    fil_f, fil_n = sys.argv[1], sys.argv[2]
    if not os.path.exists(fil_f):
        print('Ingen förra publicering, numren sätts från början.'); sys.exit(0)
    forra, nya = json.load(open(fil_f, encoding='utf-8')), json.load(open(fil_n, encoding='utf-8'))
    nya['segs'], behallna = ordna(forra, nya)
    with open(fil_n + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(nya, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(fil_n + '.tmp', fil_n)
    print(f"Numren: {behallna} av {len(nya['segs'])} sträckor har samma nummer som förra gången ({len(forra['segs'])} då).")
