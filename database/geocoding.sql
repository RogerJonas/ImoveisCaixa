create schema if not exists gis;
create extension if not exists postgis with schema gis;
grant usage on schema gis to service_role;
create table public.imovel_geo (
 id text primary key references public.imoveis(id) on delete cascade,
 uf text not null, city text not null, district text, address text not null,
 status text not null check(status in ('endereco','condominio','ambiguo','revisar','sem_correspondencia')),
 lat double precision check(lat between -34 and 6),
 lon double precision check(lon between -74 and -32),
 key text, source text not null default 'IBGE CNEFE 2022',
 checked_at timestamptz not null default now(),
 point gis.geometry(Point,4326) generated always as (gis.st_setsrid(gis.st_makepoint(lon,lat),4326)) stored,
 check ((status in ('endereco','condominio') and lat is not null and lon is not null and key is not null)
 or (status not in ('endereco','condominio') and lat is null and lon is null))
);
create index imovel_geo_point_idx on public.imovel_geo using gist(point);
create index imovel_geo_key_idx on public.imovel_geo(key);
alter table public.imovel_geo enable row level security;
revoke all on public.imovel_geo from public,anon,authenticated;
grant select on public.imovel_geo to anon,authenticated;
grant select,insert,update,delete on public.imovel_geo to service_role;
create policy geo_read on public.imovel_geo for select to anon,authenticated using(true);
create policy geo_admin on public.imovel_geo for all to service_role using(true) with check(true);
create function public.ir_clear_geo() returns trigger language plpgsql security invoker set search_path='' as $$
begin
 delete from public.imovel_geo where id=old.id;
 return new;
end $$;
revoke execute on function public.ir_clear_geo() from public,anon,authenticated;
grant execute on function public.ir_clear_geo() to service_role;
create trigger ir_geo_changed after update of uf,city,district,address on public.imoveis for each row
 when ((old.uf,old.city,old.district,old.address) is distinct from (new.uf,new.city,new.district,new.address))
 execute function public.ir_clear_geo();
