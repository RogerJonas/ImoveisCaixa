-- ImóvelRadar 2.1: fotos por URL oficial, fila administrativa e atualização atômica.
begin;

alter table public.imoveis add column photo_status text not null default 'pending'
  check (photo_status in ('pending','completed','no_photos','retry','blocked','failed'));
alter table public.imoveis add column photo_checked_at timestamptz;

create table public.imovel_fotos (
  imovel_id text not null references public.imoveis(id) on delete cascade,
  url_original text not null check (url_original ~ '^https://venda-imoveis[.]caixa[.]gov[.]br/[^[:space:]]+$'),
  url_storage text,
  ordem integer not null check (ordem between 1 and 1000),
  foto_principal boolean generated always as (ordem = 1) stored,
  content_type text not null check (content_type in ('image/jpeg','image/png','image/webp','image/gif')),
  size_bytes bigint check (size_bytes >= 0),
  coletado_em timestamptz not null default now(),
  validado_em timestamptz not null default now(),
  primary key (imovel_id,url_original)
);
create index imovel_fotos_ordem_idx on public.imovel_fotos(imovel_id,ordem);

create table public.fila_enriquecimento (
  imovel_id text primary key references public.imoveis(id) on delete cascade,
  status text not null default 'pending' check (status in ('pending','processing','completed','no_photos','retry','blocked','failed')),
  priority integer not null default 0,
  attempts integer not null default 0 check (attempts >= 0),
  next_attempt_at timestamptz not null default now(),
  last_attempt_at timestamptz,
  finished_at timestamptz,
  claim_token uuid,
  last_error text,
  check ((status='processing')=(claim_token is not null))
);
create index fila_enriquecimento_schedule_idx on public.fila_enriquecimento(priority desc,next_attempt_at,imovel_id)
  where status in ('pending','retry','completed','no_photos');
create index fila_enriquecimento_processing_idx on public.fila_enriquecimento(last_attempt_at)
  where status='processing';

alter table public.imovel_fotos enable row level security;
alter table public.fila_enriquecimento enable row level security;
revoke all on public.imovel_fotos,public.fila_enriquecimento from public,anon,authenticated,service_role;
grant select on public.imovel_fotos to anon,authenticated;
grant select,insert,update,delete on public.imovel_fotos to service_role;
grant select,insert,update on public.fila_enriquecimento to service_role;
create policy fotos_publicas_leitura on public.imovel_fotos for select to anon,authenticated using (true);
-- A fila não é acessível pela Data API pública (sem grants e sem política de acesso público).
create policy fila_administrativa on public.fila_enriquecimento for all to service_role using (true) with check (true);

-- Incorpora automaticamente novos anúncios sem alterar o importador de CSV.
create function public.imovelradar_enqueue_new() returns trigger language plpgsql security invoker set search_path=''
as $$
begin
  insert into public.fila_enriquecimento(imovel_id) values(new.id) on conflict(imovel_id) do nothing;
  return new;
end; $$;
revoke execute on function public.imovelradar_enqueue_new() from public,anon,authenticated;
grant execute on function public.imovelradar_enqueue_new() to service_role;
create trigger imovelradar_enqueue_new after insert on public.imoveis
for each row execute function public.imovelradar_enqueue_new();
insert into public.fila_enriquecimento(imovel_id) select id from public.imoveis on conflict(imovel_id) do nothing;

-- Reserva exclusiva com lease de 2 horas; somente a chave administrativa pode chamar.
create function public.imovelradar_claim_enrichment(p_limit integer default 1,p_uf text default null,p_ids text[] default null)
returns table(imovel_id text,url text,claim_token uuid)
language plpgsql security invoker set search_path=''
as $$
begin
  if p_limit is null or p_limit<1 or p_limit>50 then raise exception 'Limite inválido'; end if;
  return query
  with candidates as (
    select f.imovel_id from public.fila_enriquecimento f
    join public.imoveis i on i.id=f.imovel_id
    where ((f.status in ('pending','retry','completed','no_photos') and f.next_attempt_at<=now())
      or (f.status='processing' and f.last_attempt_at<now()-interval '2 hours'))
      and (p_uf is null or i.uf=p_uf) and (p_ids is null or f.imovel_id=any(p_ids))
    order by f.priority desc, f.next_attempt_at, f.imovel_id
    limit p_limit for update of f skip locked
  ), claimed as (
    update public.fila_enriquecimento f set status='processing',
      attempts=case when f.status in ('completed','no_photos') then 1 else f.attempts+1 end,
      last_attempt_at=now(),claim_token=gen_random_uuid()
    from candidates c where f.imovel_id=c.imovel_id
    returning f.imovel_id,f.claim_token
  )
  select c.imovel_id,i.url,c.claim_token from claimed c join public.imoveis i on i.id=c.imovel_id;
end; $$;
revoke execute on function public.imovelradar_claim_enrichment(integer,text,text[]) from public,anon,authenticated;
grant execute on function public.imovelradar_claim_enrichment(integer,text,text[]) to service_role;

-- Aplica imagem, detalhes e link oficial sem gravar arquivos ou modificar preços.
create function public.imovelradar_finish_enrichment(
  p_id text,p_claim_token uuid,p_status text,p_photos jsonb default '[]'::jsonb,
  p_details jsonb default '{}'::jsonb,p_documents jsonb default '{}'::jsonb,
  p_finance boolean default null,p_fgts boolean default null,p_error text default null)
returns jsonb language plpgsql security invoker set search_path=''
as $$
declare a integer; final_status text; photo jsonb; pos integer:=0; photo_urls jsonb; clean_details jsonb; clean_docs jsonb;
begin
  if p_status not in ('completed','no_photos','retry','blocked') then raise exception 'Status inválido';end if;
  if jsonb_typeof(p_photos) is distinct from 'array' or jsonb_array_length(p_photos)>30 or
     jsonb_typeof(p_details) is distinct from 'object' or jsonb_typeof(p_documents) is distinct from 'object' then raise exception 'Payload inválido';end if;
  select f.attempts into a from public.fila_enriquecimento f where f.imovel_id=p_id and f.status='processing' and f.claim_token=p_claim_token for update;
  if not found then raise exception 'Reserva inexistente ou vencida'; end if;
  if p_status='completed' and jsonb_array_length(p_photos)=0 then raise exception 'Sem fotos para conclusão';end if;
  if p_status='no_photos' and jsonb_array_length(p_photos)<>0 then raise exception 'Status e fotos divergentes';end if;
  -- A primeira coleta completa substitui a projeção. Tentativas parciais,
  -- falhas e páginas sem fotos preservam links já validados anteriormente.
  if p_status='completed' then delete from public.imovel_fotos where imovel_id=p_id;end if;
  if p_status<>'completed' then select coalesce(max(ordem),0) into pos from public.imovel_fotos where imovel_id=p_id; end if;
  for photo in select value from jsonb_array_elements(p_photos) loop
    if jsonb_typeof(photo) is distinct from 'object' or
       coalesce(photo->>'url','') !~ '^https://venda-imoveis[.]caixa[.]gov[.]br/[^[:space:]]+$' or
       coalesce(photo->>'content_type','') not in ('image/jpeg','image/png','image/webp','image/gif')
      then raise exception 'Foto inválida ou fora do host autorizado';end if;
    pos:=pos+1;
    insert into public.imovel_fotos(imovel_id,url_original,ordem,content_type,size_bytes)
      values(p_id,photo->>'url',pos,photo->>'content_type',(photo->>'size_bytes')::bigint)
      on conflict(imovel_id,url_original) do update set content_type=excluded.content_type,size_bytes=excluded.size_bytes,validado_em=now();
  end loop;
  select coalesce(jsonb_agg(url_original order by ordem,url_original),'[]'::jsonb) into photo_urls
    from public.imovel_fotos where imovel_id=p_id;
  select coalesce(jsonb_object_agg(key,value),'{}'::jsonb) into clean_details from jsonb_each(p_details)
    where key in ('type','rooms','garage','area','totalArea','matricula','comarca','oficio','inscricao','averbacao','description','payment','expenses','auction')
      and jsonb_typeof(value) in ('string','number');
  select coalesce(jsonb_object_agg(key,value),'{}'::jsonb) into clean_docs from jsonb_each(p_documents)
    where key in ('matricula','edital') and jsonb_typeof(value)='string'
      and (value#>>'{}') ~ '^https://([a-zA-Z0-9-]+[.])*caixa[.]gov[.]br/[^[:space:]]+$';
  final_status:=case when p_status='retry' and a>=3 then 'failed' else p_status end;
  update public.imoveis i set
    photos=case when jsonb_array_length(photo_urls)>0 then photo_urls else i.photos end,
    details=i.details||clean_details,documents=i.documents||clean_docs,
    finance=coalesce(p_finance,i.finance),fgts=coalesce(p_fgts,i.fgts),
    rooms=case when jsonb_typeof(clean_details->'rooms')='number' and (clean_details->>'rooms')::numeric between 0 and 100 and trunc((clean_details->>'rooms')::numeric)=(clean_details->>'rooms')::numeric then (clean_details->>'rooms')::integer else i.rooms end,
    area=case when jsonb_typeof(clean_details->'area')='number' and (clean_details->>'area')::numeric between 0 and 9999999999 then (clean_details->>'area')::numeric else i.area end,
    enriched_at=case when jsonb_array_length(p_photos)>0 or clean_details<>'{}'::jsonb or clean_docs<>'{}'::jsonb then now() else i.enriched_at end,
    photo_status=final_status,photo_checked_at=now()
    where i.id=p_id;
  update public.fila_enriquecimento f set status=final_status,claim_token=null,finished_at=now(),last_error=left(p_error,500),
    next_attempt_at=case final_status when 'completed' then now()+interval '30 days'
      when 'no_photos' then now()+interval '7 days' when 'retry' then now()+interval '24 hours' * a
      else 'infinity'::timestamptz end
    where f.imovel_id=p_id;
  return jsonb_build_object('id',p_id,'status',final_status,'photos',jsonb_array_length(photo_urls));
end; $$;
revoke execute on function public.imovelradar_finish_enrichment(text,uuid,text,jsonb,jsonb,jsonb,boolean,boolean,text) from public,anon,authenticated;
grant execute on function public.imovelradar_finish_enrichment(text,uuid,text,jsonb,jsonb,jsonb,boolean,boolean,text) to service_role;

commit;
