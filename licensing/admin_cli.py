"""Local administrator CLI. Run only on a trusted administrator computer.
Set WS_ADMIN_SECRET locally to a newly rotated Supabase secret key.
Never bundle this script or its credentials with the desktop installer.
"""
import argparse
import hashlib
import json
import os
import secrets
import urllib.request
import uuid

BASE = "https://szghjglrdrykifxoxhnu.supabase.co/rest/v1/"

def request(path, method="GET", body=None):
    key = os.environ["WS_ADMIN_SECRET"]
    req = urllib.request.Request(BASE + path, method=method,
        headers={"apikey":key,"Content-Type":"application/json","Prefer":"return=representation"},
        data=None if body is None else json.dumps(body).encode())
    with urllib.request.urlopen(req, timeout=15) as response:
        return json.load(response)

def main():
    p = argparse.ArgumentParser(description="Worship Studio Lizenzverwaltung")
    sub = p.add_subparsers(dest="action", required=True)
    c = sub.add_parser("create")
    c.add_argument("customer")
    c.add_argument("--devices",type=int,default=1)
    c.add_argument("--expires",default=None)
    sub.add_parser("list")
    for action in ("block","unblock"):
        sub.add_parser(action).add_argument("id",type=uuid.UUID)
    a = p.parse_args()
    if a.action == "create":
        if not 1 <= a.devices <= 100:
            p.error("devices must be between 1 and 100")
        key = "WS-" + secrets.token_urlsafe(32)
        result = request("ws_licenses","POST",{"customer_label":a.customer,
            "key_hash":hashlib.sha256(key.encode()).hexdigest(),
            "max_devices":a.devices,"expires_at":a.expires})
        print("Lizenzschlüssel (einmalig):",key)
        print("ID:",result[0]["id"])
    elif a.action == "list":
        print(json.dumps(request("ws_licenses?select=id,customer_label,enabled,expires_at,max_devices"),indent=2,ensure_ascii=False))
    else:
        result = request("ws_licenses?id=eq."+str(a.id),"PATCH",{"enabled":a.action=="unblock"})
        if not result:
            raise SystemExit("Lizenz nicht gefunden")
        print("Status geändert:",a.id)

if __name__ == "__main__":
    main()
