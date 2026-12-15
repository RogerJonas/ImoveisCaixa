const HOST='venda-imoveis.caixa.gov.br';
export function decodeEntities(s) {
  const names={amp:'&',quot:'"',apos:"'",lt:'<',gt:'>',nbsp:' ',aacute:'á',eacute:'é',iacute:'í',oacute:'ó',uacute:'ú',atilde:'ã',otilde:'õ',ccedil:'ç',ecirc:'ê',ocirc:'ô',acirc:'â'};
  return s.replace(/&(#x[0-9a-f]+|#\d+|[a-z]+);/gi,(m,k)=>{
    if(k[0]==='#'){const n=k[1].toLowerCase()==='x'?parseInt(k.slice(2),16):parseInt(k.slice(1),10);return n>=0&&n<=0x10ffff?String.fromCodePoint(n):m;}
    const v=names[k.toLowerCase()];return v?k[0]===k[0].toUpperCase()?v.toUpperCase():v:m;
  });
}
export function official(raw,base,photo=false){
  try {
    if(!raw||/^(#|javascript:|data:)/i.test(raw))return null;
    const u=new URL(decodeEntities(raw),base);
    if(u.protocol!=='https:'||u.username||u.password||u.port||!(photo?u.hostname===HOST:u.hostname==='caixa.gov.br'||u.hostname.endsWith('.caixa.gov.br')))return null;
    u.hash='';return u.href;
  }catch{return null;}
}
export function attributes(tag){
  const a={};for(const m of tag.matchAll(/([\w:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>]+))/g))a[m[1].toLowerCase()]=decodeEntities(m[2]??m[3]??m[4]);
  return a;
}
export function parse(raw,url,id){
  const cleaned=raw.replace(/<!--[^]*?-->|<script\b[^]*?<\/script\s*>|<style\b[^]*?<\/style\s*>/gi,'');
  const visible=decodeEntities(cleaned.replace(/<\/?(?:p|div|br|li|h[1-6]|tr|section)\b[^>]*>/gi,'\n').replace(/<[^>]+>/g,'')).split(/\n/).map(s=>s.replace(/[\t\u00a0 ]+/g,' ').trim()).filter(Boolean).join('\n');
  if(!visible.includes(id)||!/N[úu]mero\s+do\s+im[óo]vel|Valor de avalia[çc][ãa]o/i.test(visible))throw Error('Página não confirma os campos e o imóvel esperado');
  const photos=[];
  for(const [tag] of cleaned.matchAll(/<img\b(?:[^>"']|"[^"]*"|'[^']*')*>/gi)){
    const a=attributes(tag), src=a['data-src']||a.src||'';
    if(!/foto\s+do\s+im[óo]vel/i.test(a.alt||'')&&!/\/fotos\/|\/imagens\/imoveis\/|\/imagemimovel\//i.test(src))continue;
    const u=official(src,url,true);if(u&&!photos.includes(u))photos.push(u);
  }
  const documents={};
  for(const m of cleaned.matchAll(/<a\b((?:[^>"']|"[^"]*"|'[^']*')*)>([^]*?)<\/a\s*>/gi)){
    const label=decodeEntities(m[2].replace(/<[^>]*>/g,''));
    const key=/baixar.*matr[íi]cula/i.test(label)?'matricula':/baixar.*edital/i.test(label)?'edital':null;if(!key)continue;
    const a=attributes(m[1]);
    const candidates=[a.href,a['data-url'],...[...(a.onclick+' '+a.href).matchAll(/['"]([^'"]+\.pdf(?:\?[^'"]*)?)['"]/gi)].map(x=>x[1])];
    for(const c of candidates){const u=official(c,url);if(u&&u!==url&&/\.pdf|\/matricul|\/edita|download/i.test(u)){documents[key]=u;break;}}
  }
  const labels={type:'Tipo de im[óo]vel',rooms:'Quartos',garage:'Garagem',area:'[ÁA]rea privativa',totalArea:'[ÁA]rea total',matricula:'Matr[íi]cula(?:\\(s\\))?',comarca:'Comarca',oficio:'Of[íi]cio',inscricao:'Inscri[çc][ãa]o imobili[áa]ria',averbacao:'Averba[çc][ãa]o dos leil[õo]es negativos'};
  const details={};
  for(const [k,label] of Object.entries(labels)){
    const m=visible.match(new RegExp('(?:^|\\n)\\s*(?:'+label+')\\s*[:=]\\s*([^\\n]+)','i'));if(!m)continue;
    if(k==='rooms'||k==='area'){const n=m[1].match(/[\d.,]+/);if(n){const v=Number(n[0].includes(',')?n[0].replaceAll('.','').replace(',','.'):n[0]);if(Number.isFinite(v))details[k]=v;}}
    else details[k]=m[1].trim();
  }
  const sections={description:['Descri[çc][ãa]o:','FORMAS DE PAGAMENTO|REGRAS PARA PAGAMENTO'],payment:['FORMAS DE PAGAMENTO ACEITAS','REGRAS PARA PAGAMENTO|Corretores credenciados|Galeria de fotos'],expenses:['REGRAS PARA PAGAMENTO DAS DESPESAS','Corretores credenciados|Regras da Venda|Baixar edital|D[êe] seu lance|Fazer uma proposta|Galeria de fotos'],auction:['(?:^|\\n)Edital:','Endere[çc]o:']};
  for(const [k,[start,end]] of Object.entries(sections)){const m=visible.match(new RegExp(start+'\\s*:?\\s*([\\s\\S]*?)(?='+end+'|$)','i'));if(m&&m[1].trim())details[k]=m[1].trim().slice(0,5000);}
  const pay=details.payment||'';
  const finance=/n[ãa]o\s+(?:permite|aceita).*financiamento/i.test(pay)?false:/(?:permite|aceita).*financiamento|financiamento habitacional/i.test(pay)?true:null;
  const fgts=/n[ãa]o\s+(?:permite|aceita).*FGTS/i.test(pay)?false:/(?:permite|aceita).*FGTS/i.test(pay)?true:null;
  if(photos.length>30)throw Error('Galeria acima do limite de 30 imagens; revisão necessária');
  return {photos,details,documents,finance,fgts};
}
export function imageSignature(mime,b){
  const str=(start,n)=>String.fromCharCode(...b.slice(start,start+n));
  return mime==='image/jpeg'&&b[0]===255&&b[1]===216&&b[2]===255||mime==='image/png'&&str(0,8)==='\x89PNG\r\n\x1a\n'||mime==='image/webp'&&str(0,4)==='RIFF'&&str(8,4)==='WEBP'||mime==='image/gif'&&['GIF87a','GIF89a'].includes(str(0,6));
}
