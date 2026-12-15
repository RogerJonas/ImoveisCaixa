# Publicação

O repositório [RogerJonas/ImoveisCaixa](https://github.com/RogerJonas/ImoveisCaixa) contém o código e a documentação. O proprietário já conectou o repositório ao Cloudflare. O site publica apenas a pasta public.

## Configuração no Cloudflare Pages

No https://dash.cloudflare.com/, selecione Workers & Pages e o projeto conectado ao repositório. Confirme:

| Campo | Valor |
|---|---|
| Production branch | main |
| Framework preset | None |
| Build command | exit 0 (ou vazio) |
| Build output directory | public |
| Root directory | raiz do repositório (vazio) |
| Environment variables | nenhuma |

Cada push em main deve disparar um deploy se a integração estiver habilitada. O subdomínio real é informado pelo painel. Endereço atualmente publicado: https://imoveiscaixa.roger-jonas.workers.dev/.

## Verificação

- Abra a página inicial e carregue a demonstração; dados fictícios não são anúncios reais.
- Importe um CSV real; teste filtros, favoritos, comparador, exportação e backup.
- Confira a conexão e contagem da Central de dados, a seleção de fonte e persistência dos dados locais após recarregar.
- Confira logs de build e erros do console. Para restringir o acesso ao site, configure Cloudflare Access; a visibilidade do repositório não determina o acesso ao site.
- Para voltar a um deploy anterior, selecione um deployment bem-sucedido no painel ou reverta o commit responsável.

## Transferir dados coletados localmente

Execute o coletor Python local, exporte JSON pela Central de dados local e restaure no site publicado. A restauração substitui a base do navegador após confirmação. Antes de restaurar, salve o backup atual. O catálogo nacional compartilhado pode ser consultado em qualquer navegador; os dados privados locais não são sincronizados. Veja [importação administrativa](SUPABASE.md). Nunca envie backups, CSVs, matrículas ou credenciais ao repositório público.
