"""Cruza um catálogo JSON com arquivos ZIP CNEFE 2022, sem enviar endereços a terceiros."""
from statistics import median
import argparse,csv,io,json,math,re,unicodedata,zipfile
from collections import defaultdict,Counter
from pathlib import Path

def norm(s):
    return re.sub('[^A-Z0-9]+',' ',unicodedata.normalize('NFD',s.upper()).encode('ascii','ignore').decode()).strip()

def street(s):
    return re.sub('^(R|AV|ROD|TRAV) ',lambda m:dict(R='RUA',AV='AVENIDA',ROD='RODOVIA',TRAV='TRAVESSA')[m[1]]+' ',norm(s))

def parse(s):
    m=re.match(r'^([^,]+),\s*N[.º°]?\s*(\d+)\s*(?:,|$)',s,re.I)
    if m and int(m[2]):return street(m[1]),str(int(m[2]))

def match(items,archives,cities):
    keys=defaultdict(list)
    for c in cities:
        keys[int(c['codigo_uf']),norm(c['nome'])].append(str(c['codigo_ibge']))
    states=dict(zip('RO AC AM RR PA AP TO MA PI CE RN PB PE AL SE BA MG ES RJ SP PR SC RS MS MT GO DF'.split(),map(int,'11 12 13 14 15 16 17 21 22 23 24 25 26 27 28 29 31 32 33 35 41 42 43 50 51 52 53'.split())))
    target=defaultdict(set);hits=defaultdict(set)
    for p in items:
        ids=keys[states[p['uf']],norm(p['city'])]
        a=parse(p['address'])
        if len(ids)==1 and a:
            p['_key']=(ids[0],a[1],a[0])
            target[ids[0]].add(a[1])
    for archive in archives:
        with zipfile.ZipFile(archive) as z:
            for name in z.namelist():
                if not name.lower().endswith('.csv'):continue
                with z.open(name) as f:
                    rows=csv.reader(io.TextIOWrapper(f,encoding='utf-8-sig'),delimiter=';')
                    h=next(rows)
                    if h[2]!='COD_MUNICIPIO' or h[13]!='NUM_ENDERECO' or h[25:28]!=['LATITUDE','LONGITUDE','NV_GEO_COORD']:raise ValueError('Layout CNEFE inválido')
                    for r in rows:
                        if len(r)<28 or r[2] not in target or r[13] not in target[r[2]] or r[14].strip():continue
                        k=(r[2],r[13],street(' '.join(r[10:13])))
                        if r[27]!='1':continue
                        try:x,y=float(r[25]),float(r[26])
                        except ValueError:continue
                        if -34<x<6 and -74<y<-32:hits[k].add((norm(r[9]),x,y))
    results=[]
    for p in items:
        k=p.pop('_key',None)
        candidates=hits.get(k,set())
        row={a:p[a] for a in ('id','uf','city','district','address')}
        row['status']='revisar' if not k else 'sem_correspondencia'
        if candidates:
            row['status']='ambiguo'
            ordered=sorted(candidates)
            cx,cy=median(x for _,x,y in ordered),median(y for _,x,y in ordered)
            _,lat,lon=min(ordered,key=lambda t:math.hypot(t[1]-cx,t[2]-cy))
            if norm(p['district'] or '') and all(n==norm(p['district']) and math.hypot(x-lat,y-lon)*111320<=250 for n,x,y in ordered):
                row.update(status='condominio' if len(ordered)>1 else 'endereco',lat=lat,lon=lon,key='|'.join(k))
        results.append(row)
    return results

if __name__=='__main__':
    a=argparse.ArgumentParser()
    for arg in ('catalog','cities','output'):a.add_argument(arg,type=Path)
    a.add_argument('archives',nargs='+')
    p=a.parse_args()
    data=match(json.loads(p.catalog.read_text(encoding='utf8')),p.archives,json.loads(p.cities.read_text(encoding='utf-8-sig')))
    p.output.write_text(json.dumps(data,ensure_ascii=False),encoding='utf8')
    print(Counter(r['status'] for r in data))
