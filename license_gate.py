"""Online license gate. No unsigned offline grants are accepted."""
import hashlib
import json
import uuid
import urllib.request
from pathlib import Path
import tkinter as tk
from tkinter import simpledialog, messagebox

URL = "https://szghjglrdrykifxoxhnu.supabase.co/functions/v1/ws-license-check"
PUBLIC_KEY = "sb_publishable_DiqBoDw-O11xhpnN_9SGOQ_hS5GYh4t"
STATE = Path.home() / ".worship-studio-license.json"

def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()

def verify(key, device):
    request = urllib.request.Request(URL, data=json.dumps({
        "key_hash": digest(key.strip()), "device_hash": digest(device)
    }).encode(), headers={"Content-Type": "application/json", "apikey": PUBLIC_KEY}, method="POST")
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.load(response).get("valid") is True

def authorize(root):
    try:
        state = json.loads(STATE.read_text(encoding="utf-8"))
        if not isinstance(state, dict):
            state = {}
    except (OSError, ValueError):
        state = {}
    device = state.get("device") or uuid.uuid4().hex
    key = state.get("key")
    while True:
        if not key:
            key = simpledialog.askstring("Worship Studio aktivieren", "Lizenzschlüssel eingeben:", parent=root)
            if not key:
                return False
        try:
            if verify(key, device):
                STATE.write_text(json.dumps({"device": device, "key": key}), encoding="utf-8")
                try:
                    STATE.chmod(0o600)
                except OSError:
                    pass
                return True
            messagebox.showerror("Lizenz", "Lizenz ungültig, gesperrt oder Gerätelimit erreicht.", parent=root)
        except (OSError, ValueError):
            messagebox.showerror("Lizenzserver", "Lizenzprüfung nicht verfügbar. Internetverbindung prüfen.", parent=root)
            return False
        key = None
