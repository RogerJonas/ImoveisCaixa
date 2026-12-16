# ImóvelRadar

Plataforma independente de exploração dos imóveis disponibilizados pela CAIXA. Versão 3.0.0 — fotografias oficiais, fila de enriquecimento, catálogo compartilhado e automação diária configurada (pausada).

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
