# ImóvelRadar

Plataforma independente de exploração dos imóveis disponibilizados pela CAIXA. Versão 3.1.0 — fotografias oficiais, fila de enriquecimento, catálogo compartilhado e automação diária configurada (pausada).

## Funcionalidades

Importação de CSVs das 27 UFs, consolidação por identificador, filtros, indicadores, cartões/tabela, favoritos, comparação de até quatro imóveis, notas, simulador financeiro, histórico, exportação CSV e backup JSON. Coletor Python experimental para listas, detalhes, URLs de fotos e documentos oficiais.

Fonte: [listas oficiais](https://venda-imoveis.caixa.gov.br/sistema/download-lista.asp). Não afiliado à CAIXA. Confirme disponibilidade, documentos e condições na fonte. A base nacional é abastecida exclusivamente com dados oficiais. A demonstração local é fictícia.

## Executar localmente

Requer Python 3.9+ para coleta; nenhuma biblioteca externa. No Windows, execute `collector/INICIAR_WINDOWS.bat`. Alternativamente, na raiz:

```sh
python collector/server.py
```

Abra http://127.0.0.1:8765. Acesse Central de dados. O servidor é limitado à interface de loopback; não o exponha publicamente. Importação manual também funciona abrindo `public/index.html`.

## Fotografias e enriquecimento

O coletor administrativo `collector/enrich_catalog.py` consulta anúncios sequencialmente, valida links oficiais de fotos, identifica documentos e atualiza o Supabase. O site exibe capa, galeria e cobertura. Veja [processo de coleta de fotos](docs/COLETA_FOTOS.md).

## Catálogo nacional e banco de dados

Consulte o [site publicado](https://imoveiscaixa.roger-jonas.workers.dev/). O catálogo nacional é lido diretamente do Supabase com RLS e chave publicável. O importador administrativo `collector/publish_catalog.py` publica dados oficiais usando uma chave secreta mantida exclusivamente fora do frontend. Veja [integração Supabase e importação](docs/SUPABASE.md).

## Publicação no Cloudflare

Repositório: [`RogerJonas/ImoveisCaixa`](https://github.com/RogerJonas/ImoveisCaixa), atualmente público. Somente código-fonte e documentação devem ser publicados. O projeto já foi conectado ao Cloudflare pelo proprietário; confirme as seguintes configurações em Workers & Pages:

| Campo | Valor |
|---|---|
| Production branch | `main` |
| Framework preset | None |
| Build command | `exit 0` (ou vazio) |
| Build output directory | `public` |
| Root directory | raiz do repositório (vazio) |
| Environment variables | nenhuma para leitura pública do catálogo |

O Cloudflare publica somente `public/`. A cada push em `main`, a integração Git deve gerar um novo deploy. Consulte [documentação oficial](https://developers.cloudflare.com/pages/framework-guides/deploy-anything/).

## Diferenças entre edições

- **Web hospedada:** catálogo nacional compartilhado (Supabase, leitura pública), além de modo local com importação manual de CSV, restauração JSON e dados no IndexedDB. Não existe API Python hospedada.
- **Local:** mesmas ferramentas, mais coleta experimental sequencial de listas e páginas individuais. Em HTTP 401/403/429 a coleta é interrompida; não contorna bloqueios. Links PDF somente quando encontrados explicitamente no HTML.
- Para transferir dados enriquecidos ao catálogo nacional, use o importador administrativo com `--backup`; para manter dados exclusivamente locais, exporte/restaure o backup pela interface. Não envie CSVs, matrículas ou backups pessoais ao GitHub. O backup pode conter notas privadas.

## Documentação

- [Integração Supabase](docs/SUPABASE.md)
- [Arquitetura](docs/ARQUITETURA.md)
- [Roadmap e critérios de aceite](docs/ROADMAP.md)
- [Publicação e verificação](docs/DEPLOY.md)
- [Histórico de alterações](CHANGELOG.md)

### Automação de fotografias (2.2)

- [Processamento diário de fotografias](docs/AUTOMACAO_FOTOS.md): limite de 1.000 solicitações de imagem/dia. O agendamento foi configurado, mas está pausado por HTTP 403 durante o piloto no Supabase.

- [Cadência de uma foto por minuto (2.3)](docs/COLETA_UM_POR_MINUTO.md).

## Mapa — versão 3.0
Abra o catálogo via Cloudflare ou servidor local, selecione os filtros e clique em Mapa. Os marcadores representam contagens agregadas, nunca coordenadas exatas de imóveis. Os dados de referência são estáticos, sem alterações no banco ou envio em lote de endereços. A busca individual abre o Google Maps com o endereço selecionado.

- Municípios: https://github.com/kelvins/municipios-brasileiros (MIT, licença em public/municipios-LICENSE.txt).
- Joinville: pontos internos dos polígonos de bairros do IBGE, Censo 2022, SC_bairros_CD2022.zip. Sem correspondência de bairro, usa-se o município. Anúncios sem referência ficam disponíveis no botão separado.
- Leaflet 1.9.4 e OpenStreetMap. Antes de ampliar o tráfego, revisar https://operations.osmfoundation.org/policies/tiles/ e contratar provedor se necessário.

## 3.1 — CNEFE e PostGIS
Aplicar database/geocoding.sql antes do frontend. O Supabase mantém um registro por anúncio e indexa os pontos em SIRGAS/WGS84 para uso no mapa (SRID 4326, coordenadas originais do IBGE sem transformação de datum). Alterações no endereço removem a correspondência anterior. A Central de dados exibe a cobertura por UF.

Com Python 3.9+, definir SUPABASE_SECRET_KEY somente no ambiente administrativo. Executar na raiz:
- `python collector/geocode_batch.py --uf SC` para simular os pendentes e gerar relatório local.
- `python collector/geocode_batch.py --uf RJ SP --publish` processa e grava as UFs indicadas.
- `python collector/geocode_batch.py --uf BR` percorre as 27 UFs com pendências sem publicar. Reservar espaço para arquivos estaduais em geo-cache. O modo nacional não é agendado.
- Para reproduzir o cruzamento offline, usar `python collector/geocode.py catalogo.json municipios.json resultado.json 42_SC.zip`. O catálogo é uma lista de id, uf, city, district, address. Usar o JSON de municípios de kelvins/municipios-brasileiros e o ZIP estadual do IBGE.

Fonte: [IBGE, CNEFE 2022](https://ftp.ibge.gov.br/Cadastro_Nacional_de_Enderecos_para_Fins_Estatisticos/Censo_Demografico_2022/Arquivos_CNEFE/CSV/UF/). Leitura sequencial. Exige município, logradouro normalizado, número sem modificador, localidade igual ao bairro e NV_GEO_COORD 1. Se houver vários pontos próximos, escolhe o ponto observado mais próximo da mediana, exigindo que todos estejam a até 250 m dele. O rótulo conjunto indica agrupamento espacial, sem identificação da unidade. Ausências, divergências e formatos sem número ficam para revisão. A base censitária não confirma o estado ou endereço atual da unidade.

## 3.2 — revisão de Santa Catarina
O coletor também aceita o nível 2 do CNEFE como referência compartilhada, trata sufixos D/E e variações de grafia revisadas. Em conjuntos de apartamentos com ao menos 20 posições distintas no mesmo bairro, aceita um núcleo com 95% das posições a até 120 m do ponto representativo e todas a menos de 500 m. Não usa interpolação de rua como endereço. A carga incremental preserva registros existentes. Para reavaliar pendências, execute geocode.py offline sobre o catálogo e valide os resultados antes de gravar apenas posições ausentes.

Referência complementar de Joinville: Diário Oficial 2810, 24/09/2025, inscrição 13.11.23.29.3178, Rua Monsenhor Gercino 6315. Ponto interno do lote obtido na camada 3 de https://geo.joinville.sc.gov.br/server/rest/services/simgeo/lotes/MapServer. Essa conferência municipal é independente do processamento CNEFE.
