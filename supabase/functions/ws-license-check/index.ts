Deno.serve(async (req) => {
 const reply=(body:unknown,status=200)=>Response.json(body,{status,headers:{"Cache-Control":"no-store"}});
 if(req.method!=="POST")return reply({error:"method"},405);
 try {
 const raw=await req.text(); if(raw.length>1024)return reply({error:"size"},400);
 const {key_hash,device_hash}=JSON.parse(raw);
 if(typeof key_hash!=="string"||typeof device_hash!=="string"||! /^[a-f0-9]{64}$/.test(key_hash)||! /^[a-f0-9]{64}$/.test(device_hash))return reply({valid:false},400);
 const secret=Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;
 const res=await fetch(Deno.env.get("SUPABASE_URL")+"/rest/v1/rpc/ws_check",{method:"POST",headers:{apikey:secret,Authorization:"Bearer "+secret,"Content-Type":"application/json"},body:JSON.stringify({p_key_hash:key_hash,p_device_hash:device_hash})});
 if(!res.ok)return reply({error:"unavailable"},503);
 return reply(await res.json());
 }catch{return reply({error:"unavailable"},503);}
});