"""Coletor sequencial de links oficiais de fotografias e dados dos anúncios.

Python 3.9+. Não copia arquivos de imagem ou PDFs. Use --manifest/--results para
piloto sem credencial ou --limit para consumir fila Supabase com chave secreta.
"""
import argparse
import datetime as dt
import getpass
import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, build_opener
from server import BASE, UFS, OPENER, allowed, fetch, parse_detail
from publish_catalog import DEFAULT_URL, NoRedirect

BLOCKED={401,403,429}
MIN_INTERVAL=2.0
MAX_PHOTOS=30
DETAIL_FIELDS={'type','rooms','garage','area','totalArea','matricula','comarca','oficio','inscricao','averbacao','description','payment','expenses','auction'}
DOC_FIELDS={'matricula','edital'}

class Blocked(Exception):
    pass
class Throttle:
    def __init__(self,interval=MIN_INTERVAL):
        self.interval=max(MIN_INTERVAL,float(interval)); self.last=None
    def wait(self):
        if self.last is not None:
            time.sleep(max(0,self.interval-(time.monotonic()-self.last)))
        self.last=time.monotonic()

def valid_image_header(content_type,header):
    mime=content_type.lower().split(';')[0].strip()
    return ((mime=='image/jpeg' and header[:3]==b'\xff\xd8\xff') or
            (mime=='image/png' and header[:8]==b'\x89PNG\r\n\x1a\n') or
            (mime=='image/webp' and header[:4]==b'RIFF' and header[8:12]==b'WEBP') or
            (mime=='image/gif' and header[:6] in (b'GIF87a',b'GIF89a')))

def validate_photo(url,throttle):
    if not allowed(url): raise ValueError('Foto fora do host oficial autorizado')
    throttle.wait()
    req=Request(url,headers={'User-Agent':'ImovelRadar/2.1 (consulta de anuncios publicos)','Accept':'image/jpeg,image/png,image/webp,image/gif'})
    try:
        with OPENER.open(req,timeout=25) as r:
            if r.status!=200: raise ValueError(f'Foto HTTP {r.status}')
            mime=r.headers.get_content_type()
            head=r.read(32)
            if not valid_image_header(mime,head): raise ValueError('Resposta sem assinatura de imagem válida')
            n=r.headers.get('Content-Length')
            return {'url':url,'content_type':mime,'size_bytes':int(n) if n and n.isdigit() else None}
    except HTTPError as e:
        if e.code in BLOCKED: raise Blocked(f'Foto: HTTP {e.code}') from None
        raise ValueError(f'Foto: HTTP {e.code}') from None

def result(job,throttle):
    id_=str(job.get('imovel_id') or job.get('id') or '')
    url=job.get('url','')
    out={'imovel_id':id_,'status':'retry','photos':[],'details':{},'documents':{},'finance':None,'fgts':None,'error':None}
    if job.get('claim_token'):out['claim_token']=job['claim_token']
    try:
        if not re.fullmatch(r'\d{5,20}',id_) or not allowed(url) or urlparse(url).path.lower()!='/sistema/detalhe-imovel.asp':
            raise ValueError('ID ou link não autorizado')
        throttle.wait(); raw=fetch(url)
        if id_ not in raw: raise ValueError('Página não confirma o identificador esperado')
        d=parse_detail(raw,url)
        out['details']={k:v for k,v in d['details'].items() if k in DETAIL_FIELDS and isinstance(v,(str,int,float))}
        out['documents']={k:v for k,v in d['documents'].items() if k in DOC_FIELDS and isinstance(v,str)}
        out['finance']=d['finance'];out['fgts']=d['fgts']
        failures=[]
        for candidate in list(dict.fromkeys(d['photos']))[:MAX_PHOTOS]:
            try: out['photos'].append(validate_photo(candidate,throttle))
            except Blocked: raise
            except (ValueError,URLError,OSError) as e: failures.append(str(e)[:120])
        if failures:
            # Um link inválido não prova ausência de fotos. Preserva-se o último
            # conjunto válido e agenda nova tentativa; os dados válidos são mantidos.
            out['status']='retry';out['error']='; '.join(failures)[:500]
        else: out['status']='completed' if out['photos'] else 'no_photos'
    except HTTPError as e:
        out['status']='blocked' if e.code in BLOCKED else 'retry';out['error']=f'Anúncio: HTTP {e.code}'
    except Blocked as e:
        out['status']='blocked';out['error']=str(e)
    except (ValueError,URLError,OSError,TypeError) as e:
        out['error']=str(e)[:500]
    return out

class API:
    def __init__(self,url,key):
        p=urlparse(url)
        if p.scheme!='https' or not p.hostname or not re.fullmatch(r'[a-z0-9]+\.supabase\.co',p.hostname) or p.username or p.password or p.port not in (None,443) or p.path not in ('','/') or p.query or p.fragment:
            raise ValueError('URL Supabase inválida')
        if not key or key.startswith('sb_publishable_'):raise ValueError('Chave secreta administrativa necessária')
        self.url=url.rstrip('/')+'/rest/v1/rpc/'
        self.headers={'apikey':key,'Content-Type':'application/json','Accept':'application/json'}
        if key.startswith('eyJ'):self.headers['Authorization']='Bearer '+key
        self.opener=build_opener(NoRedirect())
    def call(self,name,body):
        request=Request(self.url+name,data=json.dumps(body,ensure_ascii=False,allow_nan=False).encode(),headers=self.headers,method='POST')
        try:
            with self.opener.open(request,timeout=40) as r:return json.load(r)
        except HTTPError as e:raise ValueError(f'Supabase HTTP {e.code}; confira a chave e a migração') from None
    def claim(self,uf):
        rows=self.call('imovelradar_claim_enrichment',{'p_limit':1,'p_uf':uf})
        return rows[0] if rows else None
    def complete(self,out):
        return self.call('imovelradar_finish_enrichment',{
            'p_id':out['imovel_id'],'p_claim_token':out['claim_token'],'p_status':out['status'],
            'p_photos':out['photos'],'p_details':out['details'],'p_documents':out['documents'],
            'p_finance':out['finance'],'p_fgts':out['fgts'],'p_error':out['error']})

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--limit',type=int,default=20,help='Máximo de anúncios por execução (1–50)')
    p.add_argument('--uf',choices=UFS)
    p.add_argument('--interval',type=float,default=MIN_INTERVAL,help='Intervalo mínimo entre requisições em segundos (>=2)')
    p.add_argument('--manifest',type=Path,help='JSON com lista de IDs, URLs e tokens (modo piloto sem gravação no banco)')
    p.add_argument('--results',type=Path,help='Diretório de resultados locais (modo manifest)')
    args=p.parse_args()
    if not 1<=args.limit<=50 or args.interval<MIN_INTERVAL:p.error('Limite 1–50; intervalo mínimo 2 segundos')
    if bool(args.manifest)!=bool(args.results):p.error('--manifest e --results precisam ser usados juntos')
    throttle=Throttle(args.interval)
    if args.manifest:
        jobs=json.loads(args.manifest.read_text(encoding='utf8'))
        if not isinstance(jobs,list) or not all(isinstance(j,dict) and re.fullmatch(r'\d{5,20}',str(j.get('imovel_id') or j.get('id') or '')) for j in jobs):p.error('Manifesto inválido: IDs devem ser numéricos')
        ids=[str(j.get('imovel_id') or j.get('id')) for j in jobs]
        if len(ids)!=len(set(ids)):p.error('Manifesto contém IDs duplicados')
        jobs=iter(jobs[:args.limit]);args.results.mkdir(parents=True,exist_ok=True)
        api=None
    else:
        key=os.environ.get('SUPABASE_SECRET_KEY') or getpass.getpass('Chave secreta do Supabase: ')
        api=API(os.environ.get('SUPABASE_URL',DEFAULT_URL),key)
    done=0;consecutive=0
    for _ in range(args.limit):
        job=api.claim(args.uf) if api else next(jobs,None)
        if not job:break
        out=result(job,throttle)
        if api:api.complete(out)
        else:
            target=args.results/(out['imovel_id']+'.json')
            tmp=target.with_suffix('.tmp');tmp.write_text(json.dumps(out,ensure_ascii=False,allow_nan=False),encoding='utf8');tmp.replace(target)
        print(f"{out['imovel_id']}: {out['status']} · {len(out['photos'])} imagens válidas · {len(out['documents'])} links oficiais"+(f" · {out['error']}" if out['error'] else ''),flush=True)
        done+=1
        if out['status']=='blocked':
            print('Interrompido por controle de acesso; nenhuma tentativa de contorno.',flush=True);return 2
        consecutive=consecutive+1 if out['status']=='retry' else 0
        if consecutive>=3:
            print('Interrompido após três falhas consecutivas. Verifique a fonte.',flush=True);return 1
    print(f'Finalizado: {done} anúncios processados.',flush=True)
    return 0
if __name__=='__main__':sys.exit(main())
