"""ImóvelRadar: servidor local sem dependências externas (Python 3.9+)."""
import json, re, threading, time, uuid, webbrowser, html, os
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.parse import urlparse, urljoin
from urllib.error import HTTPError
from html.parser import HTMLParser

ROOT=Path(__file__).resolve().parent.parent/'public'
BASE='https://venda-imoveis.caixa.gov.br'
UFS='AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO'.split()
JOBS={}; LOCK=threading.Lock(); PORT=8765

def allowed(url):
    p=urlparse(url); return p.scheme=='https' and p.hostname=='venda-imoveis.caixa.gov.br' and p.port in (None,443) and not p.username and not p.password

def official_link(url, base=BASE):
    if not url or url.startswith(('#','javascript:','data:')): return ''
    u=urljoin(base,html.unescape(url)); p=urlparse(u)
    return u if p.scheme=='https' and p.hostname and (p.hostname=='caixa.gov.br' or p.hostname.endswith('.caixa.gov.br')) and not p.username and not p.password else ''

class Redirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not allowed(newurl): raise ValueError('Redirecionamento fora do servidor oficial; coleta interrompida.')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

OPENER=build_opener(Redirect())
def fetch(url):
    if not allowed(url): raise ValueError('URL de coleta não autorizada.')
    req=Request(url,headers={'User-Agent':'ImovelRadar/1.0 (consulta local de dados publicos)','Accept':'text/html,text/csv,text/plain,*/*;q=0.5'})
    with OPENER.open(req,timeout=25) as r:
        raw=r.read(12_000_001)
        if len(raw)>12_000_000: raise ValueError('Resposta acima do limite de 12 MB.')
        c=r.headers.get_content_charset()
        for encoding in [c,'utf-8-sig','cp1252','latin1']:
            if encoding:
                try:return raw.decode(encoding)
                except (UnicodeError,LookupError):pass
    raise ValueError('Codificação desconhecida.')

class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True);self.parts=[];self.images=[];self.anchors=[];self.anchor=None;self.skip=0
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag in ('script','style'):self.skip+=1
        if tag in ('p','div','br','li','h1','h2','h3','h4','h5','tr','section'):self.parts.append('\n')
        if tag=='img':self.images.append(a)
        if tag=='a':self.anchor={'attrs':a,'text':''}
    def handle_endtag(self,tag):
        if tag in ('script','style'):self.skip=max(0,self.skip-1)
        if tag in ('p','div','li','h1','h2','h3','h4','h5','tr','section'):self.parts.append('\n')
        if tag=='a' and self.anchor:self.anchors.append(self.anchor);self.anchor=None
    def handle_data(self,t):
        if not self.skip:self.parts.append(t)
        if self.anchor:self.anchor['text']+=t

def number(s):
    if not s:return None
    try:return float(s.replace('.','').replace(',','.')) if ',' in s else float(s)
    except ValueError:return None

def parse_detail(raw,url):
    parser=PageParser();parser.feed(raw);text='\n'.join(re.sub(r'[\t\xa0 ]+',' ',line).strip() for line in ''.join(parser.parts).splitlines() if line.strip())
    if not re.search(r'N[úu]mero\s+do\s+im[óo]vel|Valor de avalia[çc][ãa]o',text,re.I):raise ValueError('Página sem os campos esperados do imóvel.')
    def get(label):
        m=re.search(r'(?:^|\n)\s*(?:'+label+r')\s*[:=]\s*([^\n]+)',text,re.I);return m.group(1).strip() if m else None
    def section(start,end):
        m=re.search(start+r'\s*:?\s*(.*?)(?='+end+r'|\Z)',text,re.I|re.S);return m.group(1).strip()[:5000] if m else None
    def amount(s):
        m=re.search(r'[\d.,]+',s or '');return number(m.group()) if m else None
    d={'type':get('Tipo de im[óo]vel'),'rooms':amount(get('Quartos')),'garage':get('Garagem'),'area':amount(get('[ÁA]rea privativa')),'totalArea':get('[ÁA]rea total'),'matricula':get('Matr[íi]cula\\(s\\)|Matr[íi]cula'),'comarca':get('Comarca'),'oficio':get('Of[íi]cio'),'inscricao':get('Inscri[çc][ãa]o imobili[áa]ria'),'averbacao':get('Averba[çc][ãa]o dos leil[õo]es negativos'),'address':section(r'\bEndere[çc]o',r'Baixar matr[íi]cula|Descri[çc][ãa]o:'),'description':section(r'\bDescri[çc][ãa]o:',r'FORMAS DE PAGAMENTO|REGRAS PARA PAGAMENTO'),'payment':section('FORMAS DE PAGAMENTO ACEITAS',r'REGRAS PARA PAGAMENTO|Corretores credenciados|Galeria de fotos'),'expenses':section('REGRAS PARA PAGAMENTO DAS DESPESAS',r'Corretores credenciados|Regras da Venda|Baixar edital|D[êe] seu lance|Fazer uma proposta|Galeria de fotos'),'auction':section(r'(?:^|\n)Edital:',r'Endere[çc]o:')}
    d={k:v for k,v in d.items() if v is not None and v!=''}
    photos=[]
    for a in parser.images:
        alt=a.get('alt','') or ''; src=a.get('data-src') or a.get('src') or ''
        if re.search(r'foto\s+do\s+im[óo]vel',alt,re.I) or re.search(r'/fotos/|/imagens/imoveis/|/imagemimovel/',src,re.I):
            u=official_link(src,url)
            if u and u not in photos:photos.append(u)
    docs={}
    for a in parser.anchors:
        txt=a['text']; key='matricula' if re.search(r'baixar.*matr[íi]cula',txt,re.I) else 'edital' if re.search(r'baixar.*edital',txt,re.I) else ''
        if not key:continue
        attrs=a['attrs']; candidates=[attrs.get('href',''),attrs.get('data-url','')]
        # Somente URLs PDF explicitamente presentes no HTML/onclick; nenhum caminho inventado.
        candidates+=re.findall(r"['\"]([^'\"]+\.pdf(?:\?[^'\"]*)?)['\"]",attrs.get('onclick','')+' '+attrs.get('href',''),re.I)
        for candidate in candidates:
            if not candidate or candidate=='#' or candidate.lower().startswith('javascript:'):continue
            u=official_link(candidate,url)
            if u and ('.pdf' in u.lower() or re.search(r'/matricul|/edita|download',u,re.I)) and u!=url:docs[key]=u;break
    pay=d.get('payment',''); finance=None;fgts=None
    if pay:
        if re.search(r'n[ãa]o\s+(?:permite|aceita).*financiamento',pay,re.I):finance=False
        elif re.search(r'(?:permite|aceita).*financiamento|financiamento habitacional',pay,re.I):finance=True
        if re.search(r'n[ãa]o\s+(?:permite|aceita).*FGTS',pay,re.I):fgts=False
        elif re.search(r'(?:permite|aceita).*FGTS',pay,re.I):fgts=True
    return {'details':d,'photos':photos[:30],'documents':docs,'finance':finance,'fgts':fgts}

def run_job(job,kind,items):
    tasks=UFS if kind=='csv' else items
    for i,task in enumerate(tasks):
        with LOCK:
            if job['cancel']:job['status']='cancelled';break
        name=task if kind=='csv' else task['id']
        try:
            if kind=='csv':
                raw=fetch(f'{BASE}/listaweb/Lista_imoveis_{task}.csv')
                if not re.search(r'n[úu]mero do im[óo]vel|n[úu]mero do bem|n[º°o.]?\s*(do )?im[óo]vel',raw,re.I) or not re.search(r'cidade|munic[íi]pio',raw,re.I):raise ValueError('Resposta não parece uma lista CSV válida.')
                result={'kind':'csv','uf':task,'text':raw}; msg='CSV recebido; validação no navegador.'
            else:
                result={'kind':'detail','id':task['id'],**parse_detail(fetch(task['url']),task['url'])};msg=f"{len(result['photos'])} fotos; {len(result['documents'])} links de documentos."
            with LOCK:job['results'].append(result);job['logs'].append(f'{name}: {msg}')
        except HTTPError as e:
            with LOCK:
                job['logs'].append(f'{name}: HTTP {e.code}.')
                if e.code in (401,403,429):job['logs'].append('Acesso negado ou limite de requisições. Coleta interrompida, sem contornar bloqueio.');job['status']='blocked'
            if e.code in (401,403,429):break
        except Exception as e:
            with LOCK:job['logs'].append(f'{name}: {str(e)[:250]}')
        finally:
            with LOCK:job['done']=i+1
        if i+1<len(tasks):time.sleep(1.5)
    with LOCK:
        if job['status']=='running':job['status']='cancelled' if job['cancel'] else 'completed'

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def respond(self,obj,code=200):
        b=json.dumps(obj,ensure_ascii=False).encode('utf-8');self.send_response(code);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(b)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(b)
    def valid_host(self):return self.headers.get('Host','') in (f'127.0.0.1:{PORT}',f'localhost:{PORT}')
    def do_GET(self):
        if not self.valid_host():return self.respond({'error':'Host local inválido.'},403)
        path=urlparse(self.path).path
        if path in ('/mapa.js','/mapa.css','/locais.json','/municipios-LICENSE.txt'):
            b=(ROOT/path[1:]).read_bytes()
            self.send_response(200)
            self.send_header('Content-Type',{'js':'text/javascript','css':'text/css','json':'application/json','txt':'text/plain'}[path.split('.')[-1]]+'; charset=utf-8')
            self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b);return
        if path in ('/','/index.html'):
            b=(ROOT/'index.html').read_bytes();self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Content-Length',str(len(b)));self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(b)
        elif path=='/api/health':self.respond({'ok':True})
        elif re.fullmatch(r'/api/jobs/[a-f0-9]+',path):
            with LOCK:
                j=JOBS.get(path.rsplit('/',1)[-1]);result=json.loads(json.dumps(j)) if j else None
            self.respond(result or {'error':'Coleta não encontrada.'},200 if result else 404)
        else:self.respond({'error':'Não encontrado.'},404)
    def do_POST(self):
        if not self.valid_host() or self.headers.get('Origin') not in (f'http://127.0.0.1:{PORT}',f'http://localhost:{PORT}',None):return self.respond({'error':'Origem inválida.'},403)
        if not self.headers.get('Content-Type','').startswith('application/json'):return self.respond({'error':'JSON obrigatório.'},415)
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=100_000:raise ValueError('Requisição inválida.')
            body=json.loads(self.rfile.read(length));path=urlparse(self.path).path
            if path=='/api/jobs':
                kind=body.get('kind');items=body.get('items',[])
                if kind not in ('csv','detail'):raise ValueError('Tipo de coleta inválido.')
                if kind=='detail':
                    if not isinstance(items,list) or not 1<=len(items)<=20:raise ValueError('Selecione de 1 a 20 imóveis.')
                    for p in items:
                        if not isinstance(p,dict) or not re.fullmatch(r'\d{5,20}',str(p.get('id',''))) or not allowed(p.get('url','')) or urlparse(p['url']).path.lower()!='/sistema/detalhe-imovel.asp':raise ValueError('Link ou ID de imóvel inválido.')
                with LOCK:
                    if any(j['status']=='running' for j in JOBS.values()):return self.respond({'error':'Já há coleta em execução.'},409)
                    JOBS.clear();jid=uuid.uuid4().hex;j={'id':jid,'status':'running','done':0,'total':27 if kind=='csv' else len(items),'logs':[],'results':[],'cancel':False};JOBS[jid]=j
                threading.Thread(target=run_job,args=(j,kind,items),daemon=True).start();return self.respond({'id':jid},201)
            if re.fullmatch(r'/api/jobs/[a-f0-9]+/cancel',path):
                with LOCK:
                    j=JOBS.get(path.split('/')[3]);
                    if j:j['cancel']=True
                return self.respond({'ok':bool(j)},200 if j else 404)
            return self.respond({'error':'Não encontrado.'},404)
        except (ValueError,TypeError,KeyError,AttributeError) as e:self.respond({'error':str(e)[:250]},400)

if __name__=='__main__':
    server=ThreadingHTTPServer(('127.0.0.1',PORT),Handler);url=f'http://127.0.0.1:{PORT}'
    print(f'ImóvelRadar em {url}\nMantenha esta janela aberta. Ctrl+C para encerrar.',flush=True)
    if os.environ.get('IMOVELRADAR_NO_BROWSER')!='1':threading.Timer(.5,lambda:webbrowser.open(url)).start()
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
