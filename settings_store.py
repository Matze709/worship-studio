"""Version-independent user settings with atomic saves and a recovery copy."""
import json
import os
import tempfile
from pathlib import Path


class SettingsError(ValueError):
    """Existing settings cannot safely be read or replaced."""


def _read(path):
    try:
        raw=path.read_bytes()
    except FileNotFoundError:
        return None
    data=json.loads(raw)
    if not isinstance(data,dict):raise ValueError('Kein Einstellungsobjekt.')
    return data


def backup_path(path):
    return path.with_name(path.name+'.bak')


def load_settings(path):
    """Return (settings, recovered) without silently replacing invalid files."""
    path=Path(path);errors=[]
    for index,candidate in enumerate((path,backup_path(path))):
        try:
            data=_read(candidate)
            if data is not None:return data,bool(index)
        except (OSError,ValueError,UnicodeError) as exc:
            errors.append((candidate,exc))
    if errors:
        raise SettingsError('Die gespeicherten Einstellungen und ihre Sicherung konnten nicht gelesen werden. '
                            'Es wurden keine Einstellungen überschrieben. Bitte prüfe den Ordner: '+str(path.parent))
    return {},False


def _atomic_bytes(path,data):
    fd,temp=tempfile.mkstemp(prefix='.'+path.name+'-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as out:
            out.write(data);out.flush();os.fsync(out.fileno())
        os.replace(temp,path)
    finally:
        if os.path.exists(temp):os.unlink(temp)


def save_settings(path,settings):
    path=Path(path)
    if not isinstance(settings,dict):raise SettingsError('Einstellungen müssen ein Objekt sein.')
    payload=json.dumps(settings,ensure_ascii=False,allow_nan=False,indent=2).encode('utf-8')
    path.parent.mkdir(parents=True,exist_ok=True)
    # Reject overwriting both an unreadable primary and an unreadable backup.
    _,recovered=load_settings(path)
    if recovered and path.exists():
        # Preserve corrupt bytes separately before restoring the good copy.
        # Do not publish a second corrupt copy under the backup name.
        from datetime import datetime
        archive=path.with_name(path.name+'.corrupt-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
        _atomic_bytes(archive,path.read_bytes())
    # Both files are updated independently, atomically. If the second write
    # fails, the previous primary remains readable and the new recovery copy
    # is also complete. No installer/version number enters either path.
    _atomic_bytes(backup_path(path),payload)
    _atomic_bytes(path,payload)
