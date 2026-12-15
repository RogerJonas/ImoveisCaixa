"""Publica SOMENTE campos oficiais no Supabase, por importação administrativa.

Use CSVs baixados da CAIXA ou um backup local real com --backup.
A chave secreta vem do ambiente ou de um prompt de senha local, nunca do HTML.
"""
import argparse
import csv
import datetime as dt
import getpass
import io
import json
import os
import re
import sys
import time
import unicodedata
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, build_opener, HTTPRedirectHandler
from server import BASE, UFS, fetch, official_link

DEFAULT_URL = 'https://ruihjfhcbdaaleihmugk.supabase.co'
FIELDS = {'type', 'rooms', 'garage', 'area', 'totalArea', 'matricula', 'comarca',
          'oficio', 'inscricao', 'averbacao', 'address', 'description', 'payment', 'expenses', 'auction'}

def norm(value):
    return ''.join(c for c in unicodedata.normalize('NFD', str(value or ''))
                   if unicodedata.category(c) != 'Mn').lower().strip()

def number(value):
    if value is None or value == '': return None
    try:
        if isinstance(value, bool): return None
        if isinstance(value, (int,float)): result = Decimal(str(value))
        else:
            text = re.sub(r'[^\d.,-]', '', str(value))
            if ',' in text: text = text.replace('.', '').replace(',', '.')
            elif re.fullmatch(r'\d{1,3}(\.\d{3})+', text): text = text.replace('.', '')
            result = Decimal(text)
        if not result.is_finite(): return None
        return float(result)
    except (InvalidOperation,ValueError,OverflowError): return None

def official_detail(url, raw):
    valid=official_link(str(url or ''), BASE)
    if valid:
        parsed=urlparse(valid)
        if parsed.hostname=='venda-imoveis.caixa.gov.br' and parsed.port in (None,443) and parsed.path.lower()=='/sistema/detalhe-imovel.asp':
            # Banco usa caminho oficial canônico.
            return BASE+'/sistema/detalhe-imovel.asp'+('?' + parsed.query if parsed.query else '')
    return BASE+'/sistema/detalhe-imovel.asp?hdnimovel='+re.sub(r'\D','',str(raw))

def yesno(value):
    if isinstance(value,bool): return value
    s=norm(value)
    if re.match(r'^(sim|s|true|1|aceita|permite)(\b|$)',s): return True
    if re.match(r'^(nao|n|false|0)(\b|$)',s): return False
    return None

def infer(desc):
    d=norm(desc)
    typ=re.search(r'\b(apartamento|casa|terreno|galpao|loja|sala comercial|imovel rural|chacara|sitio|predio)\b',d)
    rooms=re.search(r'(\d+)\s*(?:quartos?|dormit[oó]rios?)',str(desc),re.I)
    area=re.search(r'([\d.,]+)\s*m[²2]\s*(?:de\s*)?(?:area\s*)?privativa|area\s*privativa\s*[:=]?\s*([\d.,]+)',d)
    return typ.group(1).capitalize() if typ else 'Não informado', int(rooms.group(1)) if rooms else None, number(next((x for x in area.groups() if x),None)) if area else None

def stamp(): return dt.datetime.now(dt.timezone.utc).isoformat()

def clean(row, enriched=False):
    raw=str(row.get('raw') or row.get('id') or '').strip()
    id_=re.sub(r'\D','',raw).lstrip('0') or '0'
    uf=str(row.get('uf') or '').upper().strip()
    city=str(row.get('city') or '').strip()
    price=number(row.get('price'))
    if not re.fullmatch(r'\d{5,20}',id_) or uf not in UFS or not city or price is None or price<0:
        raise ValueError('Identificador, UF, cidade ou preço inválido')
    valuation=number(row.get('valuation')); discount=number(row.get('discount'))
    if valuation is not None and valuation<0: valuation=None
    if discount is None and valuation and valuation>0: discount=(1-price/valuation)*100
    desc=str(row.get('desc') or row.get('description') or '').strip()
    typ,rooms,area=infer(desc)
    rooms=number(row.get('rooms')) if row.get('rooms') is not None else rooms
    area=number(row.get('area')) if row.get('area') is not None else area
    if rooms is not None and (rooms<0 or rooms!=int(rooms)): rooms=None
    if area is not None and area<0: area=None
    out={'id':id_,'raw':raw,'uf':uf,'city':city,'district':str(row.get('district') or ''),
         'address':str(row.get('address') or ''),'description':desc,'type':str(row.get('type') or typ),
         'mode':str(row.get('mode') or 'Não informada'),'price':price,'valuation':valuation,'discount':discount,
         'rooms':int(rooms) if rooms is not None else None,'area':area,'url':official_detail(row.get('url'),raw),'last_seen_at':stamp()}
    # Omissão de campos desconhecidos preserva enriquecimento existente no UPSERT.
    if yesno(row.get('finance')) is not None: out['finance']=yesno(row['finance'])
    if enriched:
        if yesno(row.get('fgts')) is not None: out['fgts']=yesno(row['fgts'])
        details=row.get('details') or {}
        if isinstance(details,dict):
            clean_details={k:v for k,v in details.items() if k in FIELDS and isinstance(v,(str,int,float)) and not isinstance(v,bool)}
            if clean_details: out['details']=clean_details
        photos=row.get('photos') or []
        if isinstance(photos,list):
            urls=list(dict.fromkeys(u for u in (official_link(str(x)) for x in photos) if u))
            if urls: out['photos']=urls[:30]
        docs=row.get('documents') or {}
        if isinstance(docs,dict):
            links={k:official_link(str(v)) for k,v in docs.items() if k in ('matricula','edital')}
            links={k:v for k,v in links.items() if v}
            if links: out['documents']=links
        # Datas do backup não são confiáveis como data de publicação; registro da consulta apenas se há enriquecimento.
        if any(k in out for k in ('details','photos','documents')): out['enriched_at']=stamp()
    return out

HEADER = {
    'id':r'numero do imovel|numero do bem|^imovel$|^id$|^n[º°o.]?\s*(do )?imovel$',
    'uf':r'^uf$|^estado$', 'city':r'cidade|municipio', 'district':r'bairro',
    'address':r'endereco', 'price':r'^preco|valor.*venda', 'valuation':r'avaliacao',
    'discount':r'desconto', 'desc':r'descricao', 'mode':r'modalidade',
    'url':r'link|url', 'type':r'^tipo', 'finance':r'financiamento|financiavel'
}
def parse_csv(text, name, uf_hint=None):
    text=text.lstrip('\ufeff')
    for sep in (';',',','\t'):
        rows=list(csv.reader(io.StringIO(text),delimiter=sep))
        for i,row in enumerate(rows):
            keys=[norm(x) for x in row]
            idx={k:next((j for j,h in enumerate(keys) if re.search(p,h)),None) for k,p in HEADER.items()}
            if all(idx[k] is not None for k in ('id','city','price')):
                break
        else: continue
        break
    else: raise ValueError('Cabeçalho oficial não identificado')
    match=re.search(r'[_-]([A-Z]{2})(?:\.|_|-|$)',name.upper())
    fallback=uf_hint or (match.group(1) if match else '')
    entries={}; invalid=0
    for row in rows[i+1:]:
        if not any(x.strip() for x in row): continue
        raw={k:row[j].strip() if j is not None and j<len(row) else '' for k,j in idx.items()}
        raw['raw']=raw.pop('id');raw['uf']=raw['uf'] or fallback
        try:
            item=clean(raw)
            if uf_hint and item['uf']!=uf_hint: raise ValueError('UF divergente')
            if item['id'] in entries and entries[item['id']]!=item:
                # Um ID é único; não considere duplicados divergentes como novos registros.
                if any(entries[item['id']][k]!=item[k] for k in ('uf','city','price','mode')):
                    raise ValueError('ID duplicado divergente')
            entries[item['id']]=item
        except ValueError: invalid+=1
    if not entries: raise ValueError('Nenhum registro válido')
    return list(entries.values()),invalid

def read_csv(path):
    data=Path(path).read_bytes()
    try: return data.decode('utf-8-sig')
    except UnicodeDecodeError: return data.decode('cp1252')

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise ValueError('Redirecionamento inesperado do Supabase')
class Publisher:
    def __init__(self,url,key):
        parsed=urlparse(url)
        if parsed.scheme!='https' or not parsed.hostname or not re.fullmatch(r'[a-z0-9]+\.supabase\.co',parsed.hostname) or parsed.username or parsed.password or parsed.port not in (None,443) or parsed.path not in ('','/') or parsed.query or parsed.fragment:
            raise ValueError('URL de projeto Supabase inválida')
        if not key or key.startswith('sb_publishable_'): raise ValueError('Chave secreta administrativa necessária; não use chave publicável.')
        self.url=url.rstrip('/')+'/rest/v1/'
        self.headers={'apikey':key,'Content-Type':'application/json','Prefer':'resolution=merge-duplicates,return=minimal'}
        if key.startswith('eyJ'): self.headers['Authorization']='Bearer '+key
        self.opener=build_opener(NoRedirect())
    def upsert(self,table,rows,conflict):
        payload=json.dumps(rows,ensure_ascii=False,allow_nan=False).encode()
        req=Request(self.url+table+'?on_conflict='+conflict,data=payload,headers=self.headers,method='POST')
        try:
            with self.opener.open(req,timeout=60) as res:
                if res.status not in (200,201,204): raise ValueError(f'HTTP {res.status}')
        except HTTPError as exc:
            raise ValueError(f'Supabase retornou HTTP {exc.code}; confira credencial e esquema.') from None
    def publish(self,items,invalid,coverage=True):
        # Agrupar colunas idênticas: PostgREST exige chaves uniformes por array.
        # Omitir campos de enriquecimento desconhecidos evita apagar dados publicados.
        groups={}
        for item in items: groups.setdefault(tuple(sorted(item)),[]).append(item)
        for rows in groups.values():
            for i in range(0,len(rows),200):
                self.upsert('imoveis',rows[i:i+200],'id')
        if coverage:
            totals={}
            for item in items: totals[item['uf']]=totals.get(item['uf'],0)+1
            for uf,count in totals.items():
                self.upsert('importacoes_uf',[{'uf':uf,'count':count,'invalid_count':invalid if len(totals)==1 else 0,'imported_at':stamp()}],'uf')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv',nargs='*',help='Caminhos dos CSVs oficiais')
    p.add_argument('--sync',action='store_true',help='Tentar obter sequencialmente as 27 listas oficiais')
    p.add_argument('--backup',type=Path,help='Backup local real; publica apenas campos de anúncios, sem favoritos/notas')
    p.add_argument('--dry-run',action='store_true',help='Valida e conta sem escrever no banco')
    args=p.parse_args()
    if not (args.csv or args.sync or args.backup): p.error('Informe CSVs, --sync ou --backup')
    publisher=None
    if not args.dry_run:
        key=os.environ.get('SUPABASE_SECRET_KEY') or getpass.getpass('Chave secreta do Supabase (não será exibida): ')
        publisher=Publisher(os.environ.get('SUPABASE_URL',DEFAULT_URL),key)
    failures=0; total=0
    def process(items,invalid,label,coverage=True):
        nonlocal total
        if publisher: publisher.publish(items,invalid,coverage)
        total+=len(items);print(f'{label}: {len(items)} registros válidos, {invalid} ignorados.')
    for path in args.csv:
        try: process(*parse_csv(read_csv(path),Path(path).name),Path(path).name)
        except (ValueError,OSError,URLError) as e: failures+=1;print(f'{Path(path).name}: falha: {e}',file=sys.stderr)
    if args.backup:
        try:
            backup=json.loads(args.backup.read_text(encoding='utf-8'))
            if backup.get('demo') or not isinstance(backup.get('items'),dict): raise ValueError('Backup precisa conter dados reais')
            rows=[];bad=0
            for r in backup['items'].values():
                try: rows.append(clean(r,enriched=True))
                except (ValueError,AttributeError,TypeError): bad+=1
            if not rows: raise ValueError('Nenhum anúncio válido')
            process(rows,bad,'Backup de anúncios',False)
        except (ValueError,OSError,URLError) as e: failures+=1;print(f'Backup: falha: {e}',file=sys.stderr)
    if args.sync:
        for uf in UFS:
            try:
                content=fetch(f'{BASE}/listaweb/Lista_imoveis_{uf}.csv')
                process(*parse_csv(content,f'Lista_imoveis_{uf}.csv',uf),uf)
            except HTTPError as e:
                failures+=1;print(f'{uf}: CAIXA retornou HTTP {e.code}',file=sys.stderr)
                if e.code in (401,403,429):
                    print('Coleta interrompida sem contornar controles de acesso.',file=sys.stderr);break
            except (ValueError,OSError,URLError) as e: failures+=1;print(f'{uf}: falha: {e}',file=sys.stderr)
            time.sleep(1.5)
    print(f'Total: {total} registros processados; {failures} falhas. {"Sem gravação." if args.dry_run else "Confira a Central de dados."}')
    return 1 if failures else 0
if __name__=='__main__':
    sys.exit(main())
