-- Short-lived single-use job credentials: no reusable secret in pg_net headers.
alter table public.ir_photo_control add column token_until timestamptz not null default '-infinity';
update public.ir_photo_control set token_hash=extensions.digest(extensions.gen_random_bytes(32),'sha256') where singleton;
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
  return jsonb_build_object('status','started','run_id',r);
end $$;
-- Replace the inactive job command. The secret is generated for this single
-- invocation and expires after two minutes even if the HTTP call fails.
select cron.alter_job(job_id:=jobid,active:=false,command:=$ir$
do $job$
declare secret text:=encode(extensions.gen_random_bytes(32),'hex'); eligible boolean;
begin
  select c.enabled and c.pause_reason is null and (c.run_until is null or c.run_until<=now())
    and not exists(select 1 from public.ir_photo_daily d
      where d.day=(now() at time zone 'America/Sao_Paulo')::date and (d.photo_requests>=c.daily_cap or d.page_requests>=1000))
  into eligible from public.ir_photo_control c where c.singleton for update;
  if eligible then
    update public.ir_photo_control set token_hash=extensions.digest(secret,'sha256'),token_until=now()+interval '2 minutes' where singleton;
    perform net.http_post(
      url:='https://ruihjfhcbdaaleihmugk.supabase.co/functions/v1/imovelradar-photo-worker',
      headers:=jsonb_build_object('Content-Type','application/json','x-ir-job-token',secret),
      body:='{}'::jsonb,timeout_milliseconds:=90000);
  end if;
end $job$;
$ir$) from cron.job where jobname='imovelradar-photo-worker-every-5min';
