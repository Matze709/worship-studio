"""Persistent local ChurchTools credentials, independent of the installed app."""
import json
import os
import tempfile
from pathlib import Path

SERVICE='Worship Studio ChurchTools'
FILENAME='churchtools-connection.json'

def save_connection(home,address,token):
    if not address or not token:raise ValueError('Gemeinde und Login-Token fehlen.')
    home=Path(home);home.mkdir(parents=True,exist_ok=True)
    target=home/FILENAME
    fd,temp=tempfile.mkstemp(prefix='.churchtools-',dir=home)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as out:
            json.dump({'address':address,'token':token},out,ensure_ascii=False)
            out.flush();os.fsync(out.fileno())
        os.replace(temp,target)
        if os.name!='nt':os.chmod(target,0o600)
    finally:
        if os.path.exists(temp):os.unlink(temp)

def load_connection(home,legacy_address='',legacy_reader=None):
    target=Path(home)/FILENAME
    try:
        data=json.loads(target.read_text(encoding='utf-8'))
    except FileNotFoundError:
        if not legacy_address:return '', ''
        if legacy_reader is None:
            import keyring
            legacy_reader=keyring.get_password
        token=legacy_reader(SERVICE,legacy_address) or ''
        if token:save_connection(home,legacy_address,token)
        return legacy_address,token
    if not isinstance(data,dict) or not all(isinstance(data.get(k),str) and data[k] for k in ('address','token')):
        raise ValueError('Gespeicherte ChurchTools-Verbindung ist ungültig.')
    return data['address'],data['token']
