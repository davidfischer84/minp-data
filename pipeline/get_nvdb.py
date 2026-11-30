"""Laddar ner NVDB för ett län (GeoPackage) från Lastkajen. Användning: python get_nvdb.py MAPP [LÄN]"""
import sys, os, zipfile, glob
sys.path.insert(0, os.path.dirname(__file__))
import lastkajen as lk
d = sys.argv[1]; lan = sys.argv[2] if len(sys.argv) > 2 else 'Stockholms län'; os.makedirs(d, exist_ok=True)
tok = lk.login(); pk = [x for x in lk.packages(tok) if x.get('name') == lan][0]
fn = [f['name'] for f in lk.files(tok, pk['id']) if f['name'].lower().endswith('geopackage.zip')][0]
lk.download(tok, pk['id'], fn, os.path.join(d, 'f.zip'))
zipfile.ZipFile(os.path.join(d, 'f.zip')).extractall(d); os.remove(os.path.join(d, 'f.zip'))
print(glob.glob(os.path.join(d, '**', '*.gpkg'), recursive=True)[0])
