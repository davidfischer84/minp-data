import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from rdt_client import soap
open(sys.argv[1], 'w', encoding='utf-8').write(soap('HamtaDataKatalog'))
