create or replace function public.ws_manage_device(p_key_hash text,p_device_hash text,p_action text)
returns jsonb language plpgsql security invoker set search_path='' as $fn$
declare l public.ws_licenses%rowtype; d public.ws_devices%rowtype; used_count integer; active boolean; entitled boolean; reason text;
begin
 if p_key_hash is null or p_device_hash is null or p_key_hash !~ '^[0-9a-f]{64}$' or p_device_hash !~ '^[0-9a-f]{64}$' or p_action is null or p_action not in ('status','activate','release') then
  return jsonb_build_object('valid',false,'reason','invalid');
 end if;
 select * into l from public.ws_licenses where key_hash=p_key_hash for update;
 if not found then return jsonb_build_object('valid',false,'reason','invalid'); end if;
 entitled:=l.enabled and (l.expires_at is null or l.expires_at>now());
 select * into d from public.ws_devices where license_id=l.id and device_hash=p_device_hash;
 if p_action='release' then
  delete from public.ws_devices where license_id=l.id and device_hash=p_device_hash and enabled;
 elsif p_action='activate' and entitled then
  if d.device_hash is not null then
   if d.enabled then update public.ws_devices set last_seen=now() where license_id=l.id and device_hash=p_device_hash; end if;
  elsif (select count(*) from public.ws_devices where license_id=l.id and enabled)<l.max_devices then
   insert into public.ws_devices(license_id,device_hash) values(l.id,p_device_hash);
  end if;
 end if;
 select * into d from public.ws_devices where license_id=l.id and device_hash=p_device_hash;
 active:=coalesce(d.enabled,false);
 select count(*) into used_count from public.ws_devices where license_id=l.id and enabled;
 reason:=case when not l.enabled then 'blocked' when not entitled then 'expired' when d.device_hash is not null and not active then 'device_blocked' when active then 'active' when used_count>=l.max_devices then 'limit' else 'inactive' end;
 return jsonb_build_object('valid',entitled and active,'license_enabled',l.enabled,'expires_at',l.expires_at,'max_devices',l.max_devices,'used_devices',used_count,'free_devices',greatest(0,l.max_devices-used_count),'device_active',active,'reason',reason);
end $fn$;
revoke all on function public.ws_manage_device(text,text,text) from public,anon,authenticated;
grant execute on function public.ws_manage_device(text,text,text) to service_role;