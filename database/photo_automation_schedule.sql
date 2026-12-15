-- Private scheduler. No network traffic while disabled or paused.
-- The endpoint is project-specific; replace its project ref on a new installation.
revoke all on schema net from public,anon,authenticated;
revoke all on all tables in schema net from public,anon,authenticated;
revoke execute on all functions in schema net from public,anon,authenticated;
-- A 403 during the production pilot is a persistent stop, never automatically cleared.
update public.ir_photo_control set enabled=false,daily_cap=1000 where singleton;
select cron.schedule('imovelradar-photo-worker-every-5min','*/5 * * * *', $ir$
  select net.http_post(
    url:='https://ruihjfhcbdaaleihmugk.supabase.co/functions/v1/imovelradar-photo-worker',
    headers:=jsonb_build_object('Content-Type','application/json','x-ir-job-token',
      (select decrypted_secret from vault.decrypted_secrets where name='ir_photo_job_token')),
    body:='{}'::jsonb,timeout_milliseconds:=90000)
  from public.ir_photo_control c
  where c.singleton and c.enabled and c.pause_reason is null
    and (c.run_until is null or c.run_until<=now())
    and not exists(select 1 from public.ir_photo_daily d
      where d.day=(now() at time zone 'America/Sao_Paulo')::date and (d.photo_requests>=c.daily_cap or d.page_requests>=1000));
$ir$);
select cron.alter_job(job_id:=jobid,active:=false)
from cron.job where jobname='imovelradar-photo-worker-every-5min';
