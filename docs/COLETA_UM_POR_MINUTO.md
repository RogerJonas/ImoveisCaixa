# ImóvelRadar 2.3 — uma fotografia por minuto

- Agendamento: uma execução a cada minuto, um imóvel e até uma nova requisição de fotografia por execução.
- Limite rígido: intervalo móvel mínimo de 60 segundos entre reservas de fotografia, inclusive quando a origem falha; orçamento de 1.000 solicitações de imagens por dia (horário de São Paulo). A capacidade máxima teórica é 1.440/dia, mas o teto operacional continua em 1.000.
- O banco controla a última reserva e a execução exclusiva; o próximo worker aguarda a disponibilidade da janela se couber no tempo do lote.
- Galerias parciais preservam URLs validadas; a fila prioriza a continuidade das galerias incompletas quando elegíveis. A conferência de páginas, falhas, latência e pausas podem reduzir o rendimento.
- O processamento continua armazenando exclusivamente links oficiais e metadados, não os arquivos.
- HTTP 401/403/429, limitação 503 com Retry-After ou falhas consecutivas causam parada persistente; não se altera a origem ou a identidade para contornar bloqueios.

## Implantação
Após as migrações 2.2, aplicar `database/photo_automation_per_minute.sql` e implantar a versão atual de `supabase/functions/imovelradar-photo-worker`. O agendamento novo `imovelradar-photo-worker-every-minute` substitui o anterior e permanece inativo.

## Estado em 16/12/2026
Testes anteriores de 15 e 16 de dezembro receberam HTTP 403 na página de detalhe. A automação não deve ser ativada até a fonte autorizar a integração e a taxa permitida. Reduzir a frequência não garante que a restrição seja removida.

```sql
select enabled,daily_cap,pause_reason,last_photo_request_at,run_until
from public.ir_photo_control;
select jobname,schedule,active from cron.job where jobname='imovelradar-photo-worker-every-minute';
select day,photo_requests,photos_validated,page_requests
from public.ir_photo_daily order by day desc;
```
