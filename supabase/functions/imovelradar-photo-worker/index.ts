import { official, parse, imageSignature } from './parser.mjs';

const root = Deno.env.get('SUPABASE_URL')!;
const key = Deno.env.get('SUPABASE_SERVICE_ROLE_KEY')!;
const blocked = new Set([401,403,429]);
const sleep = (ms:number) => new Promise(resolve=>setTimeout(resolve,ms));
class Stop extends Error {}
class SourceBlocked extends Error {}

async function rpc(name:string,args:Record<string,unknown>){
  const r=await fetch(root+'/rest/v1/rpc/'+name,{method:'POST',headers:{apikey:key,Authorization:'Bearer '+key,'Content-Type':'application/json'},body:JSON.stringify(args),signal:AbortSignal.timeout(10000),redirect:'error'});
  if(!r.ok)throw Error('Database RPC '+name+' HTTP '+r.status);
  const body=await r.text();
  return body ? JSON.parse(body) : null;
}
function response(data:unknown,status=200){return Response.json(data,{status,headers:{'Cache-Control':'no-store'}});}
Deno.serve(async req=>{
  if(req.method!=='POST')return response({status:'method_not_allowed'},405);
  const token=req.headers.get('x-ir-job-token');
  if(!token||!/^[0-9a-f]{64}$/.test(token))return response({status:'unauthorized'},401);
  let run:string|undefined;
  try {
    const begin=await rpc('ir_photo_begin',{p_token:token});
    if(begin.status!=='started')return response({status:begin.status},begin.status==='unauthorized'?401:200);
    run=begin.run_id;
    const expires=Date.now()+65000;
    let last=0, completed=0, photos=0, photoRequested=false;
    const nextPhotoAt=begin.next_photo_at?Date.parse(begin.next_photo_at):0;
    const source=async (url:string,kind:'page'|'photo')=>{
      if(Date.now()+12000>expires)throw new Stop('Tempo do lote');
      if(official(url,url,true)!==url)throw new Error('URL fora da origem oficial');
      if(kind==='photo'){
        if(photoRequested)throw new Stop('Uma foto por execução');
        const wait=Math.max(0,nextPhotoAt-Date.now()+100);
        if(Date.now()+wait+12000>expires)throw new Stop('Aguardando o próximo minuto');
        if(wait>0)await sleep(wait);
      }
      await sleep(Math.max(0,2000-(Date.now()-last)));
      const day=await rpc('ir_photo_reserve',{p_run:run,p_kind:kind});
      if(!day)throw new Stop('Orçamento diário, cadência ou pausa');
      if(kind==='photo')photoRequested=true;
      last=Date.now();
      const signal=AbortSignal.timeout(12000);
      const r=await fetch(url,{redirect:'manual',signal,headers:{'User-Agent':'ImovelRadar/2.3 (consulta de anuncios publicos)','Accept':kind==='page'?'text/html':'image/jpeg,image/png,image/webp,image/gif'}});
      if(blocked.has(r.status)||(r.status===503&&r.headers.has('retry-after'))){await r.body?.cancel();throw new SourceBlocked('CAIXA HTTP '+r.status);}
      if(r.status!==200){await r.body?.cancel();throw Error('CAIXA HTTP '+r.status);}
      return {r,day};
    };
    const read=async(r:Response,max:number,head=false)=>{
      const reader=r.body?.getReader();if(!reader)throw Error('Resposta vazia');
      const chunks:Uint8Array[]=[];let n=0;
      try{
        while(true){const {value,done}=await reader.read();if(done)break;if(value){
          const chunk=head?value.slice(0,Math.max(0,max-n)):value;n+=chunk.length;if(n>max)throw Error('Página acima do limite');
          chunks.push(chunk);if(head&&n>=max)break;}}
      }finally{await reader.cancel().catch(()=>{});}
      const b=new Uint8Array(n);let off=0;for(const c of chunks){b.set(c,off);off+=c.length;}return b;
    };
    for(let i=0;i<1&&Date.now()+12000<expires;i++){
      const jobs=await rpc('ir_photo_claim',{p_run:run});const job=jobs[0];if(!job)break;
      const out:any={p_run:run,p_id:job.imovel_id,p_claim:job.claim_token,p_status:'retry',p_photos:[],p_details:{},p_documents:{},p_finance:null,p_fgts:null,p_error:null,p_defer:false};
      try{
        if(!/^\d{5,20}$/.test(job.imovel_id)||new URL(job.url).pathname.toLowerCase()!=='/sistema/detalhe-imovel.asp')throw Error('Anúncio inválido');
        const {r}=await source(job.url,'page');
        const data=await read(r,2_000_000);
        let raw:string;try{raw=new TextDecoder('utf-8',{fatal:true}).decode(data);}catch{raw=new TextDecoder('windows-1252').decode(data);}
        const d=parse(raw,job.url,job.imovel_id);
        out.p_details=d.details;out.p_documents=d.documents;out.p_finance=d.finance;out.p_fgts=d.fgts;
        const old=new Map<string,any>((job.existing||[]).map((p:any)=>[p.url,p]));
        const errors:string[]=[];
        let more=false;
        for(const url of d.photos){
          if(old.has(url)){out.p_photos.push(old.get(url));continue;}
          if(photoRequested){more=true;continue;}
          try{
            const {r,day}=await source(url,'photo');
            const mime=(r.headers.get('content-type')||'').split(';')[0].trim().toLowerCase();
            const size=r.headers.get('content-length');
            if(!imageSignature(mime,await read(r,32,true)))throw Error('Imagem sem assinatura válida');
            await rpc('ir_photo_validated',{p_run:run,p_day:day});
            photos++;out.p_photos.push({url,content_type:mime,size_bytes:size&&/^\d+$/.test(size)?Number(size):null});
          }catch(e){if(e instanceof Stop||e instanceof SourceBlocked)throw e;errors.push((e as Error).message);}
        }
        out.p_status=(errors.length||more)?'retry':out.p_photos.length?'completed':'no_photos';
        // A successful partial gallery resumes without consuming a retry; a real
        // failed request follows the existing failure/backoff policy.
        out.p_defer=more&&errors.length===0;
        out.p_error=errors.join('; ').slice(0,500)||null;
      }catch(e){
        out.p_error=(e as Error).message.slice(0,500);
        if(e instanceof SourceBlocked)out.p_status='blocked';
        else if(e instanceof Stop)out.p_defer=true;
      }
      await rpc('ir_photo_finish',out);
      if(out.p_defer||out.p_status==='blocked')break;
      completed++;

    }
    await rpc('ir_photo_end',{p_run:run});
    return response({status:'finished',listings:completed,photos});
  }catch(e){
    if(run)await rpc('ir_photo_end',{p_run:run,p_error:'worker_error'}).catch(()=>{});
    console.error('Photo worker failed:',(e as Error).message);
    return response({status:'worker_error'},500);
  }
});
