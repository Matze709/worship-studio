"""Online license gate. No unsigned offline grants are accepted."""
import hashlib
import json
import uuid
import os
import tempfile
import urllib.request
import urllib.error
import ssl
import certifi
from pathlib import Path
import tkinter as tk
from tkinter import simpledialog, messagebox

URL = "https://szghjglrdrykifxoxhnu.supabase.co/functions/v1/ws-license-check"
PUBLIC_KEY = "sb_publishable_DiqBoDw-O11xhpnN_9SGOQ_hS5GYh4t"
STATE = Path.home() / ".worship-studio-license.json"

def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()

def request_license(key,device,action=None):
    data={"key_hash":digest(key.strip()),"device_hash":digest(device)}
    if action is not None:data["action"]=action
    request=urllib.request.Request(URL,data=json.dumps(data).encode(),headers={"Content-Type":"application/json","apikey":PUBLIC_KEY},method="POST")
    with urllib.request.urlopen(request,timeout=15,context=ssl.create_default_context(cafile=certifi.where())) as response:
        result=json.load(response)
    if not isinstance(result,dict) or not isinstance(result.get("valid"),bool):raise ValueError("Ungültige Lizenzserverantwort.")
    if action is not None and result.get("reason")!="invalid":
        for field in ("max_devices","used_devices","free_devices"):
            if type(result.get(field)) is not int or result[field]<0:raise ValueError("Geräteinformationen fehlen.")
        if not isinstance(result.get("device_active"),bool):raise ValueError("Gerätestatus fehlt.")
    return result

def verify(key,device):
    return request_license(key,device)["valid"]

def save_license(key,device,released=False):
    fd,temp=tempfile.mkstemp(prefix=".worship-license-",dir=STATE.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as out:
            json.dump({"key":key,"device":device,"released":released},out)
            out.flush();os.fsync(out.fileno())
        os.replace(temp,STATE)
    finally:
        if os.path.exists(temp):os.unlink(temp)

def license_customer_label(result):
    """Display only the holder returned for a valid, activated license."""
    if result.get("valid") is not True or result.get("device_active") is not True:
        return "—"
    name=result.get("customer_label")
    if not isinstance(name,str) or not name.strip():
        return "Nicht vom Lizenzserver bereitgestellt"
    return name.strip()

def license_summary(result):
    from datetime import datetime,timezone
    expiry=result.get("expires_at")
    if expiry:
        end=datetime.fromisoformat(expiry.replace("Z","+00:00"))
        days=max(0,__import__("math").ceil((end-datetime.now(timezone.utc)).total_seconds()/86400))
        duration=end.astimezone().strftime("%d.%m.%Y %H:%M")+" · noch "+str(days)+" Tage"
    elif "expires_at" in result:duration="Unbefristet"
    else:duration="Unbekannt"
    return duration

def authorize(root):
    try:
        state = json.loads(STATE.read_text(encoding="utf-8"))
        if not isinstance(state, dict):
            state = {}
    except (OSError, ValueError):
        state = {}
    device = state.get("device") or uuid.uuid4().hex
    key = state.get("key")
    if key and state.get("released"):
        if not messagebox.askyesno("Lizenz aktivieren","Dieses Gerät wurde freigegeben. Jetzt wieder aktivieren?",parent=root):return False
    while True:
        if not key:
            key = simpledialog.askstring("Worship Studio aktivieren", "Lizenzschlüssel eingeben:", parent=root)
            if not key:
                return False
        try:
            if verify(key, device):
                save_license(key,device)
                return True
            messagebox.showerror("Lizenz", "Lizenz ungültig, gesperrt oder Gerätelimit erreicht.", parent=root)
        except urllib.error.HTTPError as exc:
            messagebox.showerror("Lizenzserver", f"Serverantwort HTTP {exc.code}. Bitte Support kontaktieren.", parent=root)
            return False
        except (OSError, ValueError) as exc:
            reason = getattr(exc, "reason", exc)
            messagebox.showerror("Lizenzserver", f"Verbindung fehlgeschlagen: {reason}", parent=root)
            return False
        key = None
