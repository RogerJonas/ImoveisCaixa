-- ImóvelRadar 2.0: schema do catálogo compartilhado; somente dados públicos de anúncios.
-- Executado como migração no projeto dedicado. Não contém dados de exemplo.
begin;

create table public.imoveis (
  id text primary key check (id ~ '^[0-9]{5,20}$'),
  raw text not null,
  uf text not null check (uf in ('AC','AL','AP','AM','BA','CE','DF','ES','GO','MA','MT','MS','MG','PA','PB','PR','PE','PI','RJ','RN','RS','RO','RR','SC','SP','SE','TO')),
  city text not null check (length(trim(city)) > 0),
  district text not null default '',
  address text not null default '',
  description text not null default '',
  type text not null default 'Não informado',
  mode text not null default 'Não informada',
  price numeric(14,2) not null check (price >= 0),
  valuation numeric(14,2) check (valuation >= 0),
  discount numeric(10,3),
  rooms integer check (rooms >= 0),
  area numeric(12,2) check (area >= 0),
  finance boolean,
  fgts boolean,
  url text not null check (url ~ '^https://venda-imoveis[.]caixa[.]gov[.]br/sistema/detalhe-imovel[.]asp([?]|$)'),
  details jsonb not null default '{}'::jsonb check (jsonb_typeof(details) = 'object'),
  photos jsonb not null default '[]'::jsonb check (jsonb_typeof(photos) = 'array'),
  documents jsonb not null default '{}'::jsonb check (jsonb_typeof(documents) = 'object'),
  enriched_at timestamptz,
  first_seen_at timestamptz not null default now(),
  last_seen_at timestamptz not null default now(),
  history jsonb not null default '[]'::jsonb check (jsonb_typeof(history) = 'array')
);
create index imoveis_uf_city_idx on public.imoveis(uf, city);
create index imoveis_price_idx on public.imoveis(price);
create index imoveis_discount_idx on public.imoveis(discount desc nulls last);

create table public.historico_precos (
  id bigint generated always as identity primary key,
  imovel_id text not null references public.imoveis(id) on delete cascade,
  observed_at timestamptz not null default now(),
  price numeric(14,2) not null,
  valuation numeric(14,2),
  mode text not null
);
create index historico_precos_imovel_data_idx on public.historico_precos(imovel_id, observed_at desc);

create table public.importacoes_uf (
  uf text primary key check (uf in ('AC','AL','AP','AM','BA','CE','DF','ES','GO','MA','MT','MS','MG','PA','PB','PR','PE','PI','RJ','RN','RS','RO','RR','SC','SP','SE','TO')),
  imported_at timestamptz not null default now(),
  count integer not null check (count >= 0),
  invalid_count integer not null default 0 check (invalid_count >= 0)
);

-- Trigger mantém uma projeção de alterações na própria linha para a interface,
-- e o histórico completo normalizado para consultas futuras. Nenhum histórico
-- de exemplo ou fornecido pelo cliente é aceito.
create function public.imovelradar_prepare_history() returns trigger
language plpgsql security invoker set search_path = ''
as $$
declare entry jsonb;
begin
  entry := jsonb_build_object('date', now(), 'price', new.price, 'valuation', new.valuation, 'mode', new.mode);
  if tg_op = 'INSERT' then
    new.first_seen_at := now();
    new.history := jsonb_build_array(entry);
  else
    new.first_seen_at := old.first_seen_at;
    new.history := old.history;
    if (old.price, old.valuation, old.mode) is distinct from (new.price, new.valuation, new.mode) then
      new.history := old.history || jsonb_build_array(entry);
      -- Restringe tamanho da projeção; a tabela de histórico mantém tudo.
      if jsonb_array_length(new.history) > 100 then
        new.history := new.history - 0;
      end if;
    end if;
  end if;
  return new;
end;
$$;
create function public.imovelradar_record_history() returns trigger
language plpgsql security invoker set search_path = ''
as $$
begin
  if tg_op = 'INSERT' then
    insert into public.historico_precos(imovel_id,price,valuation,mode) values(new.id,new.price,new.valuation,new.mode);
  elsif (old.price, old.valuation, old.mode) is distinct from (new.price, new.valuation, new.mode) then
    insert into public.historico_precos(imovel_id,price,valuation,mode) values(new.id,new.price,new.valuation,new.mode);
  end if;
  return new;
end;
$$;
create trigger imovelradar_prepare_history before insert or update on public.imoveis
for each row execute function public.imovelradar_prepare_history();
create trigger imovelradar_record_history after insert or update on public.imoveis
for each row execute function public.imovelradar_record_history();

alter table public.imoveis enable row level security;
alter table public.historico_precos enable row level security;
alter table public.importacoes_uf enable row level security;

revoke all on public.imoveis, public.historico_precos, public.importacoes_uf from public, anon, authenticated, service_role;
grant select on public.imoveis, public.importacoes_uf to anon, authenticated;
grant select, insert, update on public.imoveis, public.importacoes_uf to service_role;
grant select, insert on public.historico_precos to service_role;
grant usage, select on sequence public.historico_precos_id_seq to service_role;
create policy catalogo_publico_leitura on public.imoveis for select to anon, authenticated using (true);
create policy cobertura_publica_leitura on public.importacoes_uf for select to anon, authenticated using (true);

revoke execute on function public.imovelradar_prepare_history() from public, anon, authenticated;
revoke execute on function public.imovelradar_record_history() from public, anon, authenticated;
grant execute on function public.imovelradar_prepare_history() to service_role;
grant execute on function public.imovelradar_record_history() to service_role;

commit;
