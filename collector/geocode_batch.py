"""Processamento incremental por UF. Sem --publish, gera apenas relatórios locais."""
import argparse,json,os,shutil
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.parse import urlencode
from geocode import match
from geocode_lots import lots
from publish_catalog import Publisher,DEFAULT_URL,stamp

BASE='https://ftp.ibge.gov.br/Cadastro_Nacional_de_Enderecos_para_Fins_Estatisticos/Censo_Demografico_2022/Arquivos_CNEFE/CSV/UF/'
def obtain(url,path):
    if path.exists():return
    temp=path.with_suffix('.part')
    with urlopen(url,timeout=180) as response,temp.open('wb') as f:
        shutil.copyfileobj(response,f)
    temp.replace(path)

def pending(api,uf):
    rows=[]
    while True:
        query={'select':'id,uf,city,district,address,imovel_geo(status)','uf':'eq.'+uf,'order':'id.asc','limit':500}
        if rows:query['id']='gt.'+rows[-1]['id']
        with api.opener.open(Request(api.url+'imoveis?'+urlencode(query),headers=api.headers),timeout=60) as res:batch=json.load(res)
        if not batch:break
        rows.extend(batch)
    return [p for p in rows if not p.get('imovel_geo')]

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--uf',nargs='+',default=['SC'])
    parser.add_argument('--publish',action='store_true')
    parser.add_argument('--dir',type=Path,default=Path('geo-cache'))
    args=parser.parse_args()
    api=Publisher(os.getenv('SUPABASE_URL',DEFAULT_URL),os.environ['SUPABASE_SECRET_KEY'])
    args.dir.mkdir(parents=True,exist_ok=True)
    ref=args.dir/'municipios.json'
    obtain('https://raw.githubusercontent.com/kelvins/municipios-brasileiros/main/json/municipios.json',ref)
    cities=json.loads(ref.read_text(encoding='utf-8-sig'))
    states=dict(zip('RO AC AM RR PA AP TO MA PI CE RN PB PE AL SE BA MG ES RJ SP PR SC RS MS MT GO DF'.split(),'11 12 13 14 15 16 17 21 22 23 24 25 26 27 28 29 31 32 33 35 41 42 43 50 51 52 53'.split()))
    for uf in (states if args.uf==['BR'] else args.uf):
        filename=states[uf]+'_'+uf+'.zip'
        items=pending(api,uf)
        if not items:continue
        archive=args.dir/filename
        obtain(BASE+filename,archive)
        results=match(items,[archive],cities)
        by_lot={r['id']:r for r in lots(results,cities,str(archive))}
        results=[by_lot.get(r['id'],r) for r in results]
        (args.dir/(uf+'.json')).write_text(json.dumps(results,ensure_ascii=False),encoding='utf8')
        print(uf,len(results),'processados,',sum('lat' in r for r in results),'com ponto')
        if args.publish:
            payload=[dict({'lat':None,'lon':None,'key':None,'checked_at':stamp()},**r) for r in results]
            for i in range(0,len(payload),100):api.upsert('imovel_geo',payload[i:i+100],'id')
