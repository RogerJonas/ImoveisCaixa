# ImóvelRadar

Plataforma independente de exploração dos imóveis disponibilizados pela CAIXA. Versão 1.0.1 — preparação para hospedagem estática.

## Funcionalidades

Importação de CSVs das 27 UFs, consolidação por identificador, filtros, indicadores, cartões/tabela, favoritos, comparação de até quatro imóveis, notas, simulador financeiro, histórico, exportação CSV e backup JSON. Coletor Python experimental para listas, detalhes, URLs de fotos e documentos oficiais.

Fonte: [listas oficiais](https://venda-imoveis.caixa.gov.br/sistema/download-lista.asp). Não afiliado à CAIXA. Confirme disponibilidade, documentos e condições na fonte. Não há dados reais incluídos; exemplos são fictícios.

## Executar localmente

Requer Python 3.9+ para coleta; nenhuma biblioteca externa. No Windows, execute `collector/INICIAR_WINDOWS.bat`. Alternativamente, na raiz:

```sh
python collector/server.py
```

Abra http://127.0.0.1:8765. Acesse Central de dados. O servidor é limitado à interface de loopback; não o exponha publicamente. Importação manual também funciona abrindo `public/index.html`.

## Publicação Cloudflare Pages

Repositório: [`RogerJonas/ImoveisCaixa`](https://github.com/RogerJonas/ImoveisCaixa), atualmente público. Somente código-fonte e documentação devem ser publicados. O projeto já foi conectado ao Cloudflare pelo proprietário; confirme as seguintes configurações em Workers & Pages:

| Campo | Valor |
|---|---|
| Production branch | `main` |
| Framework preset | None |
| Build command | `exit 0` (ou vazio) |
| Build output directory | `public` |
| Root directory | raiz do repositório (vazio) |
| Environment variables | nenhuma |

O Cloudflare publicará somente `public/`. A cada push em `main`, o Pages fará novo deploy. Consulte [documentação oficial](https://developers.cloudflare.com/pages/framework-guides/deploy-anything/).

## Diferenças entre edições

- **Web hospedada:** importação manual de CSV, restauração JSON, todas as ferramentas de catálogo; dados ficam no IndexedDB do navegador, por origem. Não há API Python hospedada nem base nacional compartilhada.
- **Local:** mesmas ferramentas, mais coleta experimental sequencial de listas e páginas individuais. Em HTTP 401/403/429 a coleta é interrompida; não contorna bloqueios. Links PDF somente quando encontrados explicitamente no HTML.
- Para transferir dados enriquecidos, exporte backup JSON na edição local e restaure na edição hospedada. Não envie CSVs, matrículas ou backups pessoais ao GitHub. O backup pode conter notas privadas.

## Documentação

- [Arquitetura](docs/ARQUITETURA.md)
- [Roadmap e critérios de aceite](docs/ROADMAP.md)
- [Publicação e verificação](docs/DEPLOY.md)
- [Histórico de alterações](CHANGELOG.md)
