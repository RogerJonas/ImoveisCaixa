# Integração com Supabase — ImóvelRadar 2.1

A versão 2.1 adiciona as migrações de [fotografias e fila](COLETA_FOTOS.md), com validação de URLs sem copiar os arquivos.

## Projeto da aplicação
- Projeto dedicado **ImovelRadar**, região São Paulo.
- [Painel Supabase](https://supabase.com/dashboard/project/ruihjfhcbdaaleihmugk).
- Endpoint público: `https://ruihjfhcbdaaleihmugk.supabase.co`.
- O frontend utiliza exclusivamente a chave **publishable** e a API REST.
- Não é necessário configurar variáveis no Cloudflare para consultar o catálogo. Não publique chaves `sb_secret_...`, `service_role`, senhas, backups ou documentos pessoais.

A migração aplicada está registrada no Supabase como `imovelradar_catalogo_nacional` (versão `20261215210354`). A fonte SQL reproduzível está em [database/schema.sql](../database/schema.sql). Não execute novamente em um banco já migrado.

## Modelo
| Tabela | Função |
|---|---|
| `imoveis` | Um registro por identificador oficial, localização, preço, avaliação, desconto, condições, links e dados complementares. Inclui primeira/última identificação e projeção das últimas 100 mudanças de preço/avaliação/modalidade. |
| `historico_precos` | Histórico completo gerado por triggers, sem duplicar observações quando preço, avaliação e modalidade não mudam. Não exposto aos visitantes. |
| `importacoes_uf` | Metadados de última importação de CSV por UF e quantidade processada. |

RLS habilitado em todas as tabelas. Visitantes e usuários autenticados têm somente leitura de imóveis e cobertura. Escrita via chave administrativa, exclusivamente no importador local. Não há logins, favoritos/notes remotos, ou upload de PDFs nesta versão.

## Publicar dados reais

1. Baixe as listas em [CAIXA — lista de imóveis](https://venda-imoveis.caixa.gov.br/sistema/download-lista.asp).
2. Baixe/clone este repositório e instale Python 3.9+.
3. No painel do **projeto ImovelRadar**, abra Settings → API Keys e obtenha uma chave secreta administrativa para execução local (não copie a chave em chat, navegador público, arquivos Git ou frontend).
4. Na raiz do repositório, valide antes de publicar, por exemplo:

```bash
python collector/publish_catalog.py --dry-run "Caminho/Lista_imoveis_SC.csv"
```

5. Publique uma ou várias listas:

```bash
python collector/publish_catalog.py "Caminho/Lista_imoveis_SC.csv" "Caminho/Lista_imoveis_SP.csv"
```

A ferramenta solicita a chave secreta de forma oculta. Se preferir, forneça `SUPABASE_SECRET_KEY` em um ambiente local seguro. `SUPABASE_URL` é opcional e aponta, por padrão, para o projeto dedicado. Nunca adicione essas variáveis ao código público.

### Coleta direta (experimental)

```bash
python collector/publish_catalog.py --sync
```

Tenta as 27 listas da CAIXA sequencialmente, com intervalo entre requisições, e interrompe a coleta em HTTP 401/403/429. Não há contorno de controles de acesso. Se a coleta direta falhar, use os CSVs baixados manualmente. Não há agendamento ativo.

### Publicação de enriquecimento

Na edição local, importe CSVs, use o coletor de detalhes (até 20 por execução) e exporte um backup JSON. Para publicar apenas os campos públicos de anúncios do backup:

```bash
python collector/publish_catalog.py --backup "Caminho/imovelradar-backup.json" --dry-run
python collector/publish_catalog.py --backup "Caminho/imovelradar-backup.json"
```

O importador descarta favoritos, comparação, anotações privadas e histórico local, rejeita demonstração e restringe links de fotos/documentos a domínios HTTPS da CAIXA. Use **somente backups de anúncios recentes** para não substituir informações mais atuais. Os dados oficiais não são verificados quanto a alterações posteriores. O importador não baixa PDFs de matrícula, apenas registra referências e links encontrados.

## Consultar catálogo

A página hospedada inicia no catálogo nacional. Na Central de dados, clique em **Atualizar catálogo nacional**. A consulta é paginada; se houver erro, a interface sinaliza a falha. A opção **Meus arquivos locais** preserva o modo anterior com IndexedDB e não publica nada no Supabase.

## Limitações e manutenção

- Não há dados fictícios na produção; a cobertura e a quantidade disponíveis devem ser consultadas na Central de dados.
- O importador consolida por ID; grava em lotes e registra cobertura depois de processar o arquivo. Uma falha pode deixar lotes anteriores gravados; basta repetir a importação após resolver o erro. Campos complementares ausentes não são enviados.
- Imóveis ausentes de arquivos posteriores ainda **não** são removidos/desativados automaticamente. É preciso confirmar que o arquivo é um snapshot completo antes de implementar essa regra. Confirme disponibilidade diretamente no anúncio oficial.
- As consultas usam paginação de 500 itens e carregam o catálogo para os filtros atuais do frontend; acima de 100 mil registros, a interface informa o limite. A evolução será filtrar e paginar no servidor.
- O histórico no catálogo público é limitado às últimas 100 alterações; o histórico integral fica na tabela administrativa.
- Favoritos, comparações, anotações e arquivos locais não são sincronizados entre dispositivos.
