"""Complemento nacional para endereços sem número com quadra e lote explícitos."""
import csv,io,json,math,re,sys,zipfile
from collections import defaultdict
from statistics import median
from geocode import norm,street,district

def lot_id(value):
    return re.sub(r'^0+(?=[0-9])','',value.strip().upper())

def parse_lot(address):
    first=address.split(',')[0]
    if not re.search(r',\s*N[.]\s*(?:S/?N|0+)\s*,',address,re.I):return
    primary=re.fullmatch(r'(?:QUADRA|QD) *([0-9]+[A-Z]?)',norm(first))
    if not primary and not re.match(r'^(RUA|AVENIDA|AV|R|ALAMEDA|TRAVESSA) ',street(first)):return
    result=[]
    for label in ('QUADRA|QD','LOTE|LT'):
        tokens=re.findall(r'\b(?:'+label+r')[. ]*([0-9]+[A-Z]?)(?=\s*(?:,|$|(?:QD|LT|QUADRA|LOTE|BL|CASA|APTO|BLOCO|RUA|AVENIDA|CONJ|CONJUNTO|CS|PAV)\b))',address.upper())
        if len(tokens)!=1 or lot_id(tokens[0])=='0':return
        result.append(lot_id(tokens[0]))
    if primary:
        if lot_id(primary[1])!=result[0]:return
        first='QUADRA '+result[0]
    return street(first),*result

def subdivision(s):
    m=re.search(r'\b(?:CONJUNTO|CONJ|CJ)[. ]*([A-Z0-9]+)\b',s.upper())
    return lot_id(m[1]) if m else ''

def lots(rows,cities,archive):
    code=archive.split('/')[-1][:2]
    names=defaultdict(list)
    for c in cities:
        if str(c['codigo_uf'])==code:names[norm(c['nome'])].append(str(c['codigo_ibge']))
    targets=defaultdict(list);hits=defaultdict(set)
    for p in rows:
        ids=names[norm(p['city'])]
        a=parse_lot(p['address'])
        if a and p['district'] and len(ids)==1 and p['status']=='revisar':
            targets[(ids[0],district(p['district']),*a,subdivision(p['address']))].append(p)
    if not targets:return []
    with zipfile.ZipFile(archive) as z:
        for name in z.namelist():
            if not name.lower().endswith('.csv'):continue
            with z.open(name) as f:
                for line in f:
                    if b';QUADRA;' not in line or b';LOTE;' not in line:continue
                    r=next(csv.reader([line.decode('utf8')],delimiter=';'))
                    if len(r)<28 or r[27] not in ('1','2'):continue
                    pairs=dict(zip(r[15:25:2],r[16:25:2]))
                    street_name=street(' '.join(r[10:13]))
                    block=lot_id(pairs.get('QUADRA',''))
                    primary=re.fullmatch(r'QUADRA ([0-9]+[A-Z]?)',street_name)
                    if primary:
                        if block and block!=lot_id(primary[1]):continue
                        block=lot_id(primary[1])
                        street_name='QUADRA '+block
                    k=(r[2],district(r[9]),street_name,block,lot_id(pairs.get('LOTE','')),lot_id(pairs.get('CONJUNTO','')))
                    if k not in targets:continue
                    try:x,y=float(r[25]),float(r[26])
                    except ValueError:continue
                    if -34<x<6 and -74<y<-32:hits[k].add((x,y))
    out=[]
    for k,pts in hits.items():
        x,y=map(median,zip(*pts))
        dist=lambda a:math.hypot(a[0]-x,a[1]-y)*111320
        if max(map(dist,pts))>50:continue
        lat,lon=min(sorted(pts),key=dist)
        for p in targets[k]:out.append(dict(p,lat=lat,lon=lon,status='condominio',key='LOTE|'+'|'.join(k)))
    return out

if __name__=='__main__':
    rows,cities,archive,output=sys.argv[1:]
    points=lots(json.load(open(rows,encoding='utf8')),json.load(open(cities,encoding='utf-8-sig')),archive)
    with open(output,'w',encoding='utf8') as f:json.dump(points,f,ensure_ascii=False)
    print(archive,len(points))
