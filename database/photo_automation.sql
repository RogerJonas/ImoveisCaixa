-- Automated photo queue; the schedule is enabled only after an authenticated pilot.
create extension if not exists pg_cron;
create extension if not exists pg_net;
create table public.ir_photo_control (
  singleton boolean primary key default true check(singleton),
  enabled boolean not null default false,
  pause_reason text,
  daily_cap integer not null default 1000 check(daily_cap between 1 and 1000),
  token_hash bytea not null,
  run_id uuid,
  run_until timestamptz,
  failures integer not null default 0,
  last_run_at timestamptz
);
create table public.ir_photo_daily (
  day date primary key,
  photo_requests integer not null default 0 check(photo_requests between 0 and 1000),
  photos_validated integer not null default 0 check(photos_validated between 0 and photo_requests),
  page_requests integer not null default 0 check(page_requests between 0 and 1000),
  listings_finished integer not null default 0,
  failed_listings integer not null default 0,
  runs integer not null default 0
);
alter table public.ir_photo_control enable row level security;
alter table public.ir_photo_daily enable row level security;
revoke all on public.ir_photo_control,public.ir_photo_daily from public,anon,authenticated,service_role;
grant select,insert,update on public.ir_photo_control,public.ir_photo_daily to service_role;
create policy ir_photo_control_admin on public.ir_photo_control for all to service_role using(true) with check(true);
create policy ir_photo_daily_admin on public.ir_photo_daily for all to service_role using(true) with check(true);
-- Token remains encrypted in Vault; only its digest is kept in the worker control table.
do $$
declare secret text := encode(extensions.gen_random_bytes(32),'hex');
begin
  perform vault.create_secret(secret,'ir_photo_job_token','ImovelRadar private scheduler authentication');
  insert into public.ir_photo_control(token_hash) values(extensions.digest(secret,'sha256'));
end $$;
create function public.ir_photo_begin(p_token text)
returns jsonb language plpgsql security invoker set search_path='' as $$
declare c public.ir_photo_control%rowtype; d date := (now() at time zone 'America/Sao_Paulo')::date; r uuid;
begin
  select * into c from public.ir_photo_control where singleton for update;
  if p_token is null or length(p_token)<>64 or extensions.digest(p_token,'sha256')<>c.token_hash then return jsonb_build_object('status','unauthorized'); end if;
  if not c.enabled or c.pause_reason is not null then return jsonb_build_object('status','paused'); end if;
  if c.run_until>now() then return jsonb_build_object('status','busy'); end if;
  insert into public.ir_photo_daily(day) values(d) on conflict do nothing;
  if exists(select 1 from public.ir_photo_daily where day=d and (photo_requests>=c.daily_cap or page_requests>=1000)) then return jsonb_build_object('status','quota'); end if;
  r:=gen_random_uuid();
  update public.ir_photo_control set run_id=r,run_until=now()+interval '3 minutes',last_run_at=now() where singleton;
  update public.ir_photo_daily set runs=runs+1 where day=d;
  return jsonb_build_object('status','started','run_id',r);
end $$;
-- Reserve a request BEFORE I/O. Return its day to attribute validation after midnight correctly.
create function public.ir_photo_reserve(p_run uuid,p_kind text)
returns date language plpgsql security invoker set search_path='' as $$
declare c public.ir_photo_control%rowtype; d date := (now() at time zone 'America/Sao_Paulo')::date; n integer;
begin
  select * into c from public.ir_photo_control where singleton for update;
  if not c.enabled or c.pause_reason is not null or c.run_id is distinct from p_run or c.run_until<=now() then return null; end if;
  insert into public.ir_photo_daily(day) values(d) on conflict do nothing;
  if p_kind='photo' then update public.ir_photo_daily set photo_requests=photo_requests+1 where day=d and photo_requests<c.daily_cap returning photo_requests into n;
  elsif p_kind='page' then update public.ir_photo_daily set page_requests=page_requests+1 where day=d and page_requests<1000 and photo_requests<c.daily_cap returning page_requests into n;
  else raise exception 'Invalid request kind'; end if;
  return case when n is not null then d else null end;
end $$;
create function public.ir_photo_validated(p_run uuid,p_day date)
returns void language plpgsql security invoker set search_path='' as $$
begin
  if not exists(select 1 from public.ir_photo_control where singleton and run_id=p_run and run_until>now()) then raise exception 'Invalid run'; end if;
  update public.ir_photo_daily set photos_validated=photos_validated+1 where day=p_day and photos_validated<photo_requests;
end $$;
create function public.ir_photo_claim(p_run uuid)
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
    order by case f.status when 'pending' then 0 when 'retry' then 1 when 'processing' then 1 when 'no_photos' then 2 else 3 end,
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
create function public.ir_photo_finish(p_run uuid,p_id text,p_claim uuid,p_status text,p_photos jsonb,p_details jsonb,p_documents jsonb,p_finance boolean,p_fgts boolean,p_error text,p_defer boolean default false)
returns jsonb language plpgsql security invoker set search_path='' as $$
declare c public.ir_photo_control%rowtype; result jsonb; d date := (now() at time zone 'America/Sao_Paulo')::date;
begin
  select * into c from public.ir_photo_control where singleton for update;
  if c.run_id is distinct from p_run or c.run_until<=now() then raise exception 'Invalid run'; end if;
  result:=public.imovelradar_finish_enrichment(p_id,p_claim,p_status,p_photos,p_details,p_documents,p_finance,p_fgts,p_error);
  if p_defer then
    update public.fila_enriquecimento set status='retry',attempts=greatest(attempts-1,0),next_attempt_at=now()+interval '5 minutes' where imovel_id=p_id;
    update public.imoveis set photo_status='retry' where id=p_id;
  else
    insert into public.ir_photo_daily(day) values(d) on conflict do nothing;
    update public.ir_photo_daily set listings_finished=listings_finished+1,failed_listings=failed_listings+case when p_status in ('retry','blocked') then 1 else 0 end where day=d;
    update public.ir_photo_control set failures=case when p_status in ('retry','blocked') then failures+1 else 0 end,
      pause_reason=case when p_status='blocked' then 'CAIXA: acesso limitado; revisão manual necessária' when p_status='retry' and failures>=2 then 'Três falhas consecutivas; revisão manual necessária' else pause_reason end where singleton;
  end if;
  return result;
end $$;
create function public.ir_photo_end(p_run uuid,p_error text default null)
returns void language plpgsql security invoker set search_path='' as $$
begin
  update public.ir_photo_control set run_id=null,run_until=null,
    pause_reason=case when p_error is not null then 'Erro interno do coletor; revisão manual necessária' else pause_reason end
    where singleton and run_id=p_run;
end $$;
-- Only the administrative worker may execute these functions.
do $$
declare fn record;
begin
 for fn in select oid::regprocedure::text as signature from pg_proc where pronamespace='public'::regnamespace and proname in ('ir_photo_begin','ir_photo_reserve','ir_photo_validated','ir_photo_claim','ir_photo_finish','ir_photo_end') loop
  execute 'revoke execute on function '||fn.signature||' from public,anon,authenticated';
  execute 'grant execute on function '||fn.signature||' to service_role';
 end loop;
end $$;
