-- Accept numeric JSON such as 2.0 from Python and ignore nonnumeric detail fields.
begin;
create or replace function public.imovelradar_finish_enrichment(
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
      and jsonb_typeof(value) in ('string','number') and (key not in ('rooms','area') or jsonb_typeof(value)='number');
  select coalesce(jsonb_object_agg(key,value),'{}'::jsonb) into clean_docs from jsonb_each(p_documents)
    where key in ('matricula','edital') and jsonb_typeof(value)='string'
      and (value#>>'{}') ~ '^https://([a-zA-Z0-9-]+[.])*caixa[.]gov[.]br/[^[:space:]]+$';
  final_status:=case when p_status='retry' and a>=3 then 'failed' else p_status end;
  update public.imoveis i set
    photos=case when jsonb_array_length(photo_urls)>0 then photo_urls else i.photos end,
    details=i.details||clean_details,documents=i.documents||clean_docs,
    finance=coalesce(p_finance,i.finance),fgts=coalesce(p_fgts,i.fgts),
    rooms=case when jsonb_typeof(clean_details->'rooms')='number' and (clean_details->>'rooms')::numeric between 0 and 100 and trunc((clean_details->>'rooms')::numeric)=(clean_details->>'rooms')::numeric then (clean_details->>'rooms')::numeric::integer else i.rooms end,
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
commit;
