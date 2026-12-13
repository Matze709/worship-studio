create schema if not exists license_private;
revoke all on schema license_private from public,anon,authenticated;
create function public.ws_check(p_key_hash text,p_device_hash text) returns jsonb language plpgsql security invoker set search_path='' as $$
declare l public.ws_licenses%rowtype; d public.ws_devices%rowtype;
begin
if p_key_hash is null or p_device_hash is null or p_key_hash !~ '^[0-9a-f]{64}$' or p_device_hash !~ '^[0-9a-f]{64}$' then return '{"valid":false}'::jsonb; end if;
select * into l from public.ws_licenses where key_hash=p_key_hash for update;
if not found or not l.enabled or (l.expires_at is not null and l.expires_at<=now()) then return '{"valid":false}'::jsonb; end if;
select * into d from public.ws_devices where license_id=l.id and device_hash=p_device_hash;
if found then
 if not d.enabled then return '{"valid":false}'::jsonb; end if;
 update public.ws_devices set last_seen=now() where license_id=l.id and device_hash=p_device_hash;
else
 if (select count(*) from public.ws_devices where license_id=l.id and enabled)>=l.max_devices then return '{"valid":false}'::jsonb; end if;
 insert into public.ws_devices(license_id,device_hash) values(l.id,p_device_hash);
end if;
return jsonb_build_object('valid',true,'expires_at',l.expires_at);
end $$;
revoke all on function public.ws_check(text,text) from public,anon,authenticated;
grant execute on function public.ws_check(text,text) to service_role;