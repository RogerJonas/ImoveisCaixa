# ImóvelRadar 2.1 — Fotografias e enriquecimento de anúncios

## Fluxo

1. A importação das listas cria a linha do anúncio em `public.imoveis`; uma trigger inclui automaticamente o ID em `public.fila_enriquecimento`.
2. O coletor administrativo reserva um imóvel (lease de duas horas e token exclusivo), sem depender de endereço ou de nomes de arquivos supostos.
3. Consulta a URL oficial do anúncio. O HTML deve confirmar o identificador e conter os campos esperados.
4. Identifica as fotografias na galeria, pelos atributos do HTML; resolve URLs relativas e elimina duplicidades. Não tenta adivinhar caminhos de imagens numerando arquivos.
5. Para cada URL do host oficial autorizado, consulta somente o início do arquivo, verifica o tipo MIME e a assinatura JPEG/PNG/WebP/GIF. Não grava o arquivo binário.
6. A mesma página fornece campos e referências de matrícula ou edital, se explicitamente disponíveis. Não baixa PDFs nem indexa seus conteúdos.
7. Publica os resultados atomicamente; `imovel_fotos` registra a URL, ordem, tipo, tamanho informado e datas de validação; `imoveis.photos` é a projeção usada no catálogo.
8. A galeria no frontend usa carregamento sob demanda, capa, contador, navegação e acesso à imagem original. Se a origem não responder, apresenta um aviso.

## Banco de dados
- `database/enrichment.sql`: novas tabelas, colunas, triggers, políticas e funções.
- `database/enrichment_numeric_fix.sql`: correção de números decimais vindos do coletor.
- `imovel_fotos`: leitura pública, escrita pela chave administrativa; somente URLs da origem oficial.
- `fila_enriquecimento`: leitura/escrita administrativas, RLS e ausência de permissões de visitantes.
- `imoveis.photo_status` e `photo_checked_at`: estado público resumido, sem detalhes internos de erros.
- `imovelradar_claim_enrichment` e `imovelradar_finish_enrichment`: funções SQL SECURITY INVOKER com EXECUTE restrito a service_role. As atualizações de fotos/detalhes não alteram preço, avaliação, modalidade ou histórico de preços.

| Estado | Significado |
|---|---|
| pending | Aguardando a primeira consulta |
| processing | Reserva administrativa ativa |
| completed | Uma ou mais imagens verificadas |
| no_photos | Página válida; nenhuma foto localizada |
| retry | Falha temporária ou link candidato inválido |
| blocked | Acesso negado/limite; intervenção manual necessária |
| failed | Três tentativas malsucedidas |

O coletor não executa tentativas de contorno; interrompe a execução em HTTP 401/403/429 ou após três falhas seguidas. As imagens antigas válidas são preservadas em consultas incompletas. Após sucesso, revisão futura pode ser feita em 30 dias (sem fotos, 7 dias; falha temporária, 24h multiplicadas pelo número de tentativas). A reserva vencida pode ser retomada.

## Executar localmente (Python 3.9+)

Na raiz do repositório:

```bash
python collector/enrich_catalog.py --limit 20
python collector/enrich_catalog.py --limit 50 --uf SC --interval 3
```

A chave secreta Supabase é solicitada sem exibição; opcionalmente forneça `SUPABASE_SECRET_KEY` por um ambiente seguro. O processo consulta um anúncio por vez, com intervalo mínimo de dois segundos entre requisições, e limita a 50 anúncios por execução. Não execute instâncias em paralelo. O limite é operacional, não autorização de taxa da CAIXA; ajuste segundo as condições do portal.

### Piloto sem chave no ambiente

Para amostra administrativamente selecionada, um manifesto JSON contém apenas ID e URL oficiais. `--manifest ... --results ... --limit 50` gera um JSON de resultado por ID. O manifesto não altera o Supabase; um administrador reserva e publica por meio das funções SQL, usando o token da reserva. Não publique manifestos ou resultados de coleta no repositório.

## Controle e continuidade

A Central de dados mostra imóveis consultados e imóveis com fotos, não o conteúdo da fila privada. Para continuar a coleta nacional, executar o comando acima em lotes. A automação periódica ainda não foi ativada; será configurada após validar o piloto e as condições de utilização/acesso. Não replicamos imagens no Storage/R2. Antes de armazenar ou republicar cópias, verifique as permissões de uso da fonte. Os links podem deixar de responder quando a CAIXA altera o anúncio. Imagens não demonstram necessariamente o estado atual do imóvel.

A integração histórica de backups locais permanece disponível para dados do catálogo; prefira o coletor 2.1 para validar fotos e manter tabela normalizada e fila sincronizadas.

## Atualização 2.2 — automação diária
A automação de até 1.000 solicitações de imagens por dia foi preparada no Supabase. Consulte [AUTOMACAO_FOTOS.md](AUTOMACAO_FOTOS.md) para arquitetura, auditoria e estado operacional. Em 15/12/2026, o piloto recebeu HTTP 403 na fonte, por isso o agendamento está inativo até autorização de acesso.
