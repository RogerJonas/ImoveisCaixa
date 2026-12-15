import test from 'node:test';
import assert from 'node:assert/strict';
import {parse,official,imageSignature} from '../supabase/functions/imovelradar-photo-worker/parser.mjs';
const u='https://venda-imoveis.caixa.gov.br/sistema/detalhe-imovel.asp?hdnimovel=1444412780537';
const raw=`<p>Número do imóvel: 1444412780537</p><p>Quartos: 2</p><p>Área privativa: 56,10</p>
<img alt="Foto do imóvel" src="/fotos/a.jpg"><img alt="Foto do imóvel" data-src="/fotos/a.jpg">
<img src="/fotos/b.jpg"><img alt="Foto do imóvel" src="https://other.test/a.jpg"><img src="/logo.png">
<a onclick="window.open('/matriculas/a.pdf')">Baixar matrícula</a>
<a href="/editais/a.pdf">Baixar edital</a>`;
test('extract official photos, deduplicate, parse fields and explicit document links',()=>{
 const x=parse(raw,u,'1444412780537');
 assert.deepEqual(x.photos,['https://venda-imoveis.caixa.gov.br/fotos/a.jpg','https://venda-imoveis.caixa.gov.br/fotos/b.jpg']);
 assert.equal(x.details.rooms,2);assert.equal(x.details.area,56.1);
 assert.equal(x.documents.matricula,'https://venda-imoveis.caixa.gov.br/matriculas/a.pdf');
 assert.equal(x.documents.edital,'https://venda-imoveis.caixa.gov.br/editais/a.pdf');
});
test('reject invalid pages and foreign image hosts',()=>{
 assert.throws(()=>parse(raw,u,'123456'));
 assert.equal(official('https://venda-imoveis.caixa.gov.br.evil.test/fotos/a.jpg',u,true),null);
 assert.equal(official('https://evil@venda-imoveis.caixa.gov.br/fotos/a.jpg',u,true),null);
});
test('image signature must match declared MIME',()=>{
 assert.ok(imageSignature('image/jpeg',Uint8Array.of(255,216,255)));
 assert.ok(!imageSignature('image/png',Uint8Array.of(255,216,255)));
 assert.ok(!imageSignature('image/jpeg',new TextEncoder().encode('<html>')));
});
