"""Enkel klient för Transportstyrelsens öppna RDT-webbtjänst (STFS)."""
import html, re, urllib.request, urllib.error, uuid
URL = 'https://rdt.transportstyrelsen.se/rdtws/ExternalWebService.asmx'
NS = 'http://www.vv.se/rdt/'

def soap(method, params=None, timeout=300):
    body = ''.join(f'<{k}>{html.escape(v)}</{k}>' for k, v in (params or {}).items())
    env = ('<?xml version="1.0" encoding="utf-8"?><soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">'
           f'<soap:Body><{method} xmlns="{NS}">{body}</{method}></soap:Body></soap:Envelope>')
    req = urllib.request.Request(URL, data=env.encode('utf-8'), headers={
        'Content-Type': 'text/xml; charset=utf-8', 'SOAPAction': f'"{NS}{method}"', 'User-Agent': 'MinP/1.0 (+https://minp.se)'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode('utf-8')
    except urllib.error.HTTPError as e:
        raise RuntimeError('SOAP-fel %s: %s' % (e.code, e.read().decode('utf-8', 'replace')[:4000]))
    m = re.search(rf'<{method}Result>(.*)</{method}Result>', raw, re.S)
    return html.unescape(m.group(1)) if m else raw

def transaction(typ, tags):
    ti = ''.join(f'<transactionInformation><tag>{k}</tag><value>{v}</value></transactionInformation>' for k, v in [('TransaktionsTyp', typ)] + list(tags))
    tx = f'<CR_ChangeTransaction><transactionid>{str(uuid.uuid4()).upper()}</transactionid>{ti}</CR_ChangeTransaction>'
    return ('<?xml version="1.0" encoding="utf-8"?>'
            '<GI xmlns:xsd="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" version="1.0.0">'
            '<exchangeMetadata><datasetCitation><title>MinP</title><date><date>' + __import__('datetime').date.today().isoformat() + '</date><dateType>Creation</dateType></date>'
            '<citedResponsibleParty><organisationName>MinP</organisationName><role>user</role></citedResponsibleParty></datasetCitation>'
            '<applicationSchemaCitation><title>SS 63 70 04</title><date><date>2005-10-01</date><dateType>Revision</dateType></date>'
            '<citedResponsibleParty><organisationName>SIS/Stanli</organisationName><role>Publisher</role></citedResponsibleParty></applicationSchemaCitation>'
            '<encoding><ruleCitation><title>SS-EN ISO 19118:2006</title><date><date>2006-07-07</date><dateType>Revision</dateType></date></ruleCitation>'
            '<toolName>MinP</toolName><toolVersion>1.0</toolVersion></encoding></exchangeMetadata>'
            f'<dataset>{tx}</dataset></GI>')
