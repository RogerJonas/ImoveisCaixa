let radarMap,radarToken=0,radarCenter,radarSource;
function closeRadar(){
 radarToken++;
 if(radarMap){radarCenter=[radarMap.getCenter(),radarMap.getZoom()];radarMap.remove();radarMap=null}
}
function loadRadar(){
 return radarSource??=Promise.all([fetch('locais.json').then(r=>r.json()),new Promise((ok,fail)=>{
 if(window.L)return ok();
 const s=document.createElement('script');s.src='https://unpkg.com/leaflet@1.9.4/dist/leaflet.js';s.onload=ok;s.onerror=fail;document.head.append(s)
 })]).catch(e=>{radarSource=null;throw e})
}
async function showRadar(items){
 const token=radarToken,root=$('results');
 root.className='panel radar';root.innerHTML='<p>Carregando mapa…</p>';
 let geo;
 try{[geo]=await loadRadar()}catch{if(token===radarToken)root.innerHTML='<p>Mapa indisponível. Confira sua conexão ou volte à lista. <button onclick="render()">Tentar de novo</button></p>';return}
 if(token!==radarToken)return;
 const key=s=>norm(s).replace(/[^a-z0-9]/g,''),groups=new Map(),missing=[];
 let districtCount=0,located=0;
 for(const p of items){
  const city=p.uf+key(p.city),district=city==='SCjoinville'&&geo.districts[key(p.district)];
  const addr=addressPoint(p);
  const xy=addr?[addr.lat,addr.lon]:district||geo.cities[city];
  if(!xy){missing.push(p);continue}
  if(addr)located++;else if(district)districtCount++;
  const id=addr?xy.join(','):city+(district?'/'+key(p.district):'');
  if(!groups.has(id))groups.set(id,{xy,label:addr?p.address.split(',').slice(0,2).join(','):district?p.district:p.city+' / '+p.uf,level:addr?(addr.status==='endereco'?'Endereço IBGE':'Referência do conjunto'):district?'Bairro':'Município',rows:[]});
  groups.get(id).rows.push(p);
 }
 const points=[...groups.values()];
 root.innerHTML='<div class="radarTop"><strong>Localização aproximada</strong><span id="precision"></span><button id="resetRadar">Ver todos</button></div><div class="radarBody"><div id="mapCanvas" aria-label="Mapa de referências geográficas"></div><div class="radarSide"><div id="mapCount"></div><div id="mapRows"></div></div></div><div class="radarFoot">Preços indicam referências de endereço do CNEFE 2022. Números indicam grupos ou áreas aproximadas. Consulte o endereço do anúncio antes de traçar uma rota. · Bairros de Joinville © IBGE 2022 · <a href="/municipios-LICENSE.txt" target="_blank">Municípios</a></div>';
 $('precision').textContent=num(located)+' por endereço · '+num(districtCount)+' por bairro · '+num(items.length-located-districtCount-missing.length)+' por município';
 const map=radarMap=L.map('mapCanvas',{scrollWheelZoom:false,zoomSnap:.25,attributionControl:true});
 const layer=L.layerGroup().addTo(map);
 const tiles=L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:18,attribution:'© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'}).addTo(map);
 let tileOK=false;
 tiles.on('tileload',()=>tileOK=true);
 tiles.on('tileerror',()=>{if(!tileOK&&radarMap===map)$('mapCanvas').classList.add('tileProblem')});
 tiles.on('tileload',()=>$('mapCanvas')?.classList.remove('tileProblem'));
 const fit=()=>points.length?map.fitBounds(points.map(g=>g.xy),{padding:[40,40],maxZoom:located?16:13}):map.setView([-14,-52],4);
 const signature=items.length+'|'+items[0]?.id+'|'+items.at(-1)?.id+'|'+$('city').value+'|'+$('uf').value;
 if(radarCenter&&showRadar.previous===signature)map.setView(...radarCenter);else fit();
 showRadar.previous=signature;
 function list(rows,title){
  $('mapCount').textContent=title+' · '+num(rows.length);
  let count=0;const box=$('mapRows');box.replaceChildren();box.scrollTop=0;
  function more(){
   box.querySelector('.moreRows')?.remove();
   for(const p of rows.slice(count,count+30)){
    const q=[p.address,p.district,p.city,p.uf,'Brasil'].filter(Boolean).join(', ');
    box.insertAdjacentHTML('beforeend','<article><div><b>'+fmt(p.price)+'</b> <span>'+ (Number.isFinite(p.discount)?num(p.discount)+'% de desconto':'')+'</span></div><strong>'+esc(p.type)+' · '+esc(p.city)+' / '+esc(p.uf)+'</strong><p>'+(addressPoint(p)?(p.imovel_geo.status==='condominio'?'Referência do conjunto':'Endereço IBGE')+' · ':'')+esc(p.district)+' · '+esc(p.address)+'</p><div><button data-action="detail" data-id="'+esc(p.id)+'">Detalhes</button> <button aria-label="Favoritar" data-action="fav" data-id="'+esc(p.id)+'">'+(fav(p)?'♥':'♡')+'</button> <a target="_blank" rel="noopener" href="https://www.google.com/maps/search/?api=1&query='+encodeURIComponent(q)+'">Buscar endereço ↗</a></div></article>');
   }
   count+=30;if(count<rows.length){let b=document.createElement('button');b.className='moreRows';b.textContent='Mostrar mais';b.onclick=more;box.append(b)}
  }more()
 }
 function draw(){
  layer.clearLayers();const cells=new Map(),bounds=map.getBounds();
  for(const g of points){
   if(!bounds.contains(g.xy))continue;
   const pos=map.latLngToContainerPoint(g.xy),k=Math.floor(pos.x/100)+'/'+Math.floor(pos.y/58);
   if(!cells.has(k))cells.set(k,[]);cells.get(k).push(g)
  }
  const visible=[];
  for(const gs of cells.values()){
   const rows=gs.flatMap(g=>g.rows);visible.push(...rows);
   const title=gs.length===1?gs[0].level+' · '+gs[0].label:gs.length+' regiões';
   const priced=gs.length===1&&addressPoint(rows[0])&&rows.every(p=>Number.isFinite(p.price));
   const price=priced?(rows.length>1?'desde ':'')+'R$ '+num(Math.min(...rows.map(p=>p.price))/1000)+' mil':'';
   const pin=L.marker(gs[0].xy,{title,icon:L.divIcon({className:'radarPin'+(priced?' pricePin':''),html:priced?price:num(rows.length),iconSize:[priced?112:48,34],iconAnchor:[priced?56:24,17]})}).addTo(layer);
   pin.bindTooltip(esc(title));
   pin.on('click',()=>{
    if(gs.length>1&&map.getZoom()<17){map.fitBounds(gs.map(g=>g.xy),{padding:[40,40],maxZoom:17});return}
    list(rows,title);layer.eachLayer(m=>m.getElement()?.classList.toggle('selected',m===pin))
   })
  }
  const ids=new Set(visible.map(p=>p.id));list(items.filter(p=>ids.has(p.id)),'Nesta área')
 }
 map.on('moveend',draw);draw();
 $('resetRadar').onclick=()=>{fit();draw()};
 if(missing.length){let b=document.createElement('button');b.textContent=num(missing.length)+' sem localização';b.onclick=()=>list(missing,'Sem localização');$('resetRadar').before(b)}
}

function addressPoint(p){
 const g=p.imovel_geo;
 return g&&['endereco','condominio'].includes(g.status)&&Number.isFinite(g.lat)&&Number.isFinite(g.lon)?g:null
}
function renderCoverage(items){
 const panel=$('geoCoverage');
 if(!panel)return;
 if(!items.length){panel.replaceChildren();return}
 const counts=new Map();
 for(const p of items){
  for(const k of ['Brasil',p.uf]){
   if(!counts.has(k))counts.set(k,[0,0,0,0,0]);
   let v=counts.get(k);v[0]++;
   if(p.imovel_geo){v[1]++;if(addressPoint(p))v[p.imovel_geo.status==='endereco'?2:3]++;else v[4]++}
  }
 }
 const [n,t,e,c,r]=counts.get('Brasil');
 panel.innerHTML='<details><summary><b>Geocodificação · '+num(e+c)+' com coordenadas de '+num(n)+'</b></summary><p>'+num(t)+' processados · '+num(r)+' para revisar · '+num(n-t)+' aguardando processamento</p><div style="overflow:auto"><table class="table"><thead><tr><th>UF</th><th>Total</th><th>Processados</th><th>Endereço</th><th>Conjunto</th><th>Revisão</th></tr></thead><tbody>'+[...counts].sort().map(([uf,v])=>'<tr><td>'+esc(uf)+'</td>'+v.map(x=>'<td>'+num(x)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div></details>'
}
