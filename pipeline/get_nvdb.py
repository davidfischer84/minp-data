"""Laddar ner NVDB för Stockholms län (GeoPackage) från Lastkajen. Användning: python get_nvdb.py MAPP"""
import sys, os, zipfile, glob
sys.path.insert(0, os.path.dirname(__file__))
import lastkajen as lk
d = sys.argv[1]; os.makedirs(d, exist_ok=True)
tok = lk.login(); pk = [x for x in lk.packages(tok) if x.get('name') == 'Stockholms län'][0]
fn = [f['name'] for f in lk.files(tok, pk['id']) if f['name'].lower().endswith('geopackage.zip')][0]
lk.download(tok, pk['id'], fn, os.path.join(d, 'f.zip'))
zipfile.ZipFile(os.path.join(d, 'f.zip')).extractall(d); os.remove(os.path.join(d, 'f.zip'))
print(glob.glob(os.path.join(d, '**', '*.gpkg'), recursive=True)[0])
