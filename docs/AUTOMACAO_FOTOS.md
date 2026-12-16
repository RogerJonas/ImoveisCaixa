# Coleta automática de fotos — versão 2.2 (histórico)

**Atualização 2.3:** [uma fotografia por minuto](COLETA_UM_POR_MINUTO.md) substitui a cadência de cinco minutos.

## Meta e arquitetura
- Até **1.000 solicitações de fotografias por dia**, com registro separado das validações efetivas e das páginas de anúncios consultadas.
- Orçamento diário também de até 1.000 consultas a páginas; o dia reinicia à meia-noite de São Paulo.
- Supabase Cron a cada cinco minutos, uma Edge Function autenticada (até seis imóveis por lote), uma execução por vez, intervalo mínimo de dois segundos entre requisições.
- Fila prioriza imóveis pendentes antes de revisitar galeria já processada. Uma interrupção por orçamento/tempo não consome uma tentativa; preserva fotos verificadas e permite continuação posterior.
- A validação lê o cabeçalho binário e verifica tipo MIME, sem copiar arquivos para Storage. Matrícula, edital e detalhes somente quando encontrados no HTML oficial.
- 401/403/429 ou 503 com Retry-After geram pausa persistente. Três falhas seguidas ou erro interno também param o coletor. Não há retentativa automática quando pausado.

## Estado em 15/12/2026
A função e as migrações foram implantadas em ImóvelRadar. No piloto autorizado de até três fotos, a primeira página do anúncio respondeu HTTP 403 à Edge Function. A coleta foi corretamente interrompida, sem validar novas imagens; a chamada sem credencial obteve 401. O agendamento é cadastrado mas fica **inativo** até revisão e autorização de acesso pela CAIXA. Não usar outro IP, infraestrutura ou credenciais para contornar a recusa. A meta é teto de processamento, não garantia de 1.000 novas fotos disponíveis a cada dia.

## Instalação e operação
1. Aplicar `database/photo_automation.sql` após as migrações de enriquecimento.
2. Implantar `supabase/functions/imovelradar-photo-worker` como Edge Function. É autenticada pelo token privado de 256 bits, validado por uma RPC restrita ao service_role; não utiliza o JWT público do visitante. O piloto usou um segredo no Vault. A migração final invalida esse segredo e passa a usar um token de uso único, gerado no banco para cada execução, com validade de dois minutos; nunca incluir credenciais no repositório.
3. Aplicar `database/photo_automation_schedule.sql` e depois `database/photo_automation_one_time_token.sql` (agendamento inicialmente inativo). O endpoint nessas migrações é específico do projeto.
4. Só após autorização de acesso pela CAIXA e revisão das condições/taxas permitidas, o administrador pode avaliar um novo piloto e a ativação. Não iniciar instâncias locais em paralelo; a cota é do coletor automatizado, não de scripts externos.

## Monitoramento administrativo
```sql
select enabled,daily_cap,pause_reason,failures,last_run_at,run_until
from public.ir_photo_control;

select day,photo_requests,photos_validated,page_requests,listings_finished,failed_listings,runs
from public.ir_photo_daily order by day desc;

select status,count(*) from public.fila_enriquecimento group by status order by status;

select jobname,schedule,active from cron.job
where jobname='imovelradar-photo-worker-every-minute';
```

Não consulte nem imprima o token, o hash ou cabeçalhos privados. O pg_net é uma extensão gerenciada; os grants padrão do schema net não puderam ser revogados pelo administrador do projeto, portanto o token é de uso único e expira rapidamente. Não exponha o schema net pela Data API. A fila e contadores são dados administrativos, não expostos ao visitante. Os dados do catálogo e imagens previamente validadas permanecem disponíveis.
