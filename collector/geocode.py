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

def canonical(s):
    s=street(re.split(r'\s*\(ANTIGA\b',s,flags=re.I)[0])
    s=re.sub(r'^RUA 502 BERTHA WEEGE$', 'RUA BERTHA WEEGE',s)
    return re.sub(r'\bD AGUIAR\b','DE AGUIAR',s)

def district(s):
    return norm(s or '').replace('N SRA LOURDES','NOSSA SENHORA DE LOURDES').replace('SAYONARA','SAIONARA')

def match(items,archives,cities):
    keys=defaultdict(list)
    for c in cities:
        keys[int(c['codigo_uf']),norm(c['nome'])].append(str(c['codigo_ibge']))
    states=dict(zip('RO AC AM RR PA AP TO MA PI CE RN PB PE AL SE BA MG ES RJ SP PR SC RS MS MT GO DF'.split(),map(int,'11 12 13 14 15 16 17 21 22 23 24 25 26 27 28 29 31 32 33 35 41 42 43 50 51 52 53'.split())))
    wanted=set();target=defaultdict(set);hits=defaultdict(set);multi=set()
    for p in items:
        ids=keys[states[p['uf']],norm(p['city'])]
        a=parse(p['address'])
        if a:a=(canonical(p['address'].split(',')[0]),a[1])
        if not a:
            special=re.match(r'^([^,]+), N[.] (\d+)-?([DE])(?:,|$)',p['address'],re.I)
            if special:a=(canonical(special[1]),special[2]+special[3].upper())
        if len(ids)==1 and a:
            p['_key']=(ids[0],a[1],a[0])
            target[ids[0]].add(a[1].rstrip("DE"))
            wanted.add(p["_key"])
    for archive in archives:
        with zipfile.ZipFile(archive) as z:
            for name in z.namelist():
                if not name.lower().endswith('.csv'):continue
                with z.open(name) as f:
                    rows=csv.reader(io.TextIOWrapper(f,encoding='utf-8-sig'),delimiter=';')
                    h=next(rows)
                    if h[2]!='COD_MUNICIPIO' or h[13]!='NUM_ENDERECO' or h[25:28]!=['LATITUDE','LONGITUDE','NV_GEO_COORD']:raise ValueError('Layout CNEFE inválido')
                    for r in rows:
                        if len(r)<28 or r[2] not in target or r[13] not in target[r[2]]:continue
                        k=(r[2],r[13]+norm(r[14]),canonical(' '.join(r[10:13])))
                        if k not in wanted and not r[2].startswith('42'):continue
                        if r[27] not in ('1','2'):continue
                        if r[27]=='2':multi.add(k)
                        try:x,y=float(r[25]),float(r[26])
                        except ValueError:continue
                        if -34<x<6 and -74<y<-32:hits[k].add((district(r[9]),x,y))
    results=[]
    for p in items:
        k=p.pop('_key',None)
        if k and k[0].startswith('42') and k not in hits:
            # Variações auditadas apenas para os endereços do piloto SC.
            aliases={
                ('10002095', 'RUA GERMANO NEUDORF'): 'RUA GERMANO NEUNDORF',
                ('1444417624290', 'RUA SENADOR TEOTONIO VILELLA'): 'RUA SENADOR TEOTONIO VILELA',
                ('1444419619510', 'RUA VICTOR CELESTINO DE OLIVEIRA'): 'RUA CORONEL VICTOR CELESTINO DE OLIVEIRA',
                ('1787701221548', 'MARGINAL RODOVIA BR 101 KM 200 280M'): 'MARGINAL BR 101',
                ('8444402006586', 'RUA MARECHAL MASCARENHAS DE MORAES N 1453 303 QD 4'): 'RUA MARECHAL MASCARENHAS DE MORAES',
                ('8444423062108', 'RUA SANTA LURDES'): 'RUA SANTA LOURDES',
                ('8555525893450', 'RUA ROLF F PENSKY'): 'RUA ROLF F PENSKI',
                ('8555529757594', 'RUA JOSEFINA BORSATTO'): 'RUA JOSEFINA BORSATO',
                ('8787703585200', 'RUA ALEXANDRE LORENZET'): 'RUA ALEXANDRE LUIZ LORENZET',
            }
            alt=aliases.get((p['id'],p['address'].split(',')[0]))
            if alt:k=(k[0],k[1],alt)
        candidates=hits.get(k,set())
        row={a:p[a] for a in ('id','uf','city','district','address')}
        row['status']='revisar' if not k else 'sem_correspondencia'
        if candidates:
            row['status']='ambiguo'
            ordered=sorted(candidates)
            cx,cy=median(x for _,x,y in ordered),median(y for _,x,y in ordered)
            _,lat,lon=min(ordered,key=lambda t:math.hypot(t[1]-cx,t[2]-cy))
            distances=[math.hypot(x-lat,y-lon)*111320 for _,x,y in ordered]
            compact=max(distances)<=250
            # Conjuntos grandes: tolerar pontos isolados apenas em núcleos densos.
            dense=(len(ordered)>=20 and 'APTO' in norm(p['address'])
                   and sum(d<=120 for d in distances)>=.95*len(ordered)
                   and max(distances)<500)
            if district(p['district']) and all(n==district(p['district']) for n,_,_ in ordered) and (compact or dense):
                row.update(status='condominio' if k in multi or len(ordered)>1 else 'endereco',lat=lat,lon=lon,key='|'.join(k))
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
