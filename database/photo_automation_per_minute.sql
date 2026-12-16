-- v2.3: one photo reservation per rolling minute, including failed requests.
-- Leave the production worker and scheduler disabled until the source authorizes access.
alter table public.ir_photo_control add column last_photo_request_at timestamptz;
update public.ir_photo_control set enabled=false,daily_cap=1000 where singleton;
create or replace function public.ir_photo_begin(p_token text)
returns jsonb language plpgsql security invoker set search_path='' as $$
declare c public.ir_photo_control%rowtype; d date := (now() at time zone 'America/Sao_Paulo')::date; r uuid;
begin
  select * into c from public.ir_photo_control where singleton for update;
  if p_token is null or length(p_token)<>64 or c.token_until<=now() or extensions.digest(p_token,'sha256')<>c.token_hash then return jsonb_build_object('status','unauthorized'); end if;
  update public.ir_photo_control set token_until='-infinity',token_hash=extensions.digest(extensions.gen_random_bytes(32),'sha256') where singleton;
  if not c.enabled or c.pause_reason is not null then return jsonb_build_object('status','paused'); end if;
  if c.run_until>now() then return jsonb_build_object('status','busy'); end if;
  insert into public.ir_photo_daily(day) values(d) on conflict do nothing;
  if exists(select 1 from public.ir_photo_daily where day=d and (photo_requests>=c.daily_cap or page_requests>=1000)) then return jsonb_build_object('status','quota'); end if;
  r:=gen_random_uuid();
  update public.ir_photo_control set run_id=r,run_until=now()+interval '3 minutes',last_run_at=now() where singleton;
  update public.ir_photo_daily set runs=runs+1 where day=d;
  return jsonb_build_object('status','started','run_id',r,'next_photo_at',case when c.last_photo_request_at is not null then c.last_photo_request_at+interval '60 seconds' else null end);
end $$;
create or replace function public.ir_photo_reserve(p_run uuid,p_kind text)
returns date language plpgsql security invoker set search_path='' as $$
declare c public.ir_photo_control%rowtype; d date := (now() at time zone 'America/Sao_Paulo')::date; n integer;
begin
  select * into c from public.ir_photo_control where singleton for update;
  if not c.enabled or c.pause_reason is not null or c.run_id is distinct from p_run or c.run_until<=now() then return null; end if;
  insert into public.ir_photo_daily(day) values(d) on conflict do nothing;
  if p_kind='photo' then
    -- Claim the rolling 60-second slot while holding the same singleton lock.
    if c.last_photo_request_at is not null and clock_timestamp()<c.last_photo_request_at+interval '60 seconds' then return null; end if;
    update public.ir_photo_daily set photo_requests=photo_requests+1 where day=d and photo_requests<c.daily_cap returning photo_requests into n;
    if n is not null then update public.ir_photo_control set last_photo_request_at=clock_timestamp() where singleton; end if;
  elsif p_kind='page' then update public.ir_photo_daily set page_requests=page_requests+1 where day=d and page_requests<1000 and photo_requests<c.daily_cap returning page_requests into n;
  else raise exception 'Invalid request kind'; end if;
  return case when n is not null then d else null end;
end $$;
create or replace function public.ir_photo_claim(p_run uuid)
returns table(imovel_id text,url text,claim_token uuid,existing jsonb)
language plpgsql security invoker set search_path='' as $$
begin
  if not exists(select 1 from public.ir_photo_control where singleton and run_id=p_run and run_until>now() and enabled and pause_reason is null)
  then return; end if;
  return query
  with candidate as (
    select f.imovel_id,f.status from public.fila_enriquecimento f
    where (f.status in ('pending','retry','completed','no_photos') and f.next_attempt_at<=now())
      or (f.status='processing' and f.last_attempt_at<now()-interval '2 hours')
    order by case when f.status='retry' and exists(select 1 from public.imovel_fotos p where p.imovel_id=f.imovel_id) then 0
      when f.status='pending' then 1 when f.status in ('retry','processing') then 2 when f.status='no_photos' then 3 else 4 end,
      f.priority desc,f.next_attempt_at,f.imovel_id limit 1 for update skip locked
  ), claimed as (
    update public.fila_enriquecimento f set status='processing',attempts=case when c.status in ('completed','no_photos') then 1 else f.attempts+1 end,
      last_attempt_at=now(),claim_token=gen_random_uuid() from candidate c where f.imovel_id=c.imovel_id
      returning f.imovel_id,f.claim_token,c.status
  )
  select c.imovel_id,i.url,c.claim_token,
    case when c.status in ('pending','retry','processing') then coalesce((select jsonb_agg(jsonb_build_object('url',p.url_original,'content_type',p.content_type,'size_bytes',p.size_bytes) order by p.ordem) from public.imovel_fotos p where p.imovel_id=c.imovel_id and p.validado_em>now()-interval '7 days'),'[]'::jsonb) else '[]'::jsonb end
  from claimed c join public.imoveis i on i.id=c.imovel_id;
end $$;

-- Rename the job to match its new cadence; the original job stays inactive throughout.
select cron.schedule('imovelradar-photo-worker-every-minute','* * * * *',command)
from cron.job where jobname='imovelradar-photo-worker-every-5min';
select cron.alter_job(job_id:=jobid,active:=false)
from cron.job where jobname='imovelradar-photo-worker-every-minute';
select cron.unschedule(jobid)
from cron.job where jobname='imovelradar-photo-worker-every-5min';
