"""Native, macro-free PowerPoint playback. Office owns the actual slideshow."""
import shutil
import subprocess
import sys
import uuid
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from presentation_import import MAX_SOURCE, MAX_SLIDES

def powerpoint_available():
    return sys.platform == 'darwin' and any(
        (base / 'Microsoft PowerPoint.app').is_dir()
        for base in (Path('/Applications'), Path.home() / 'Applications'))

def slide_count(path):
    path = Path(path)
    if path.suffix.lower() != '.pptx' or not path.is_file() or path.stat().st_size > MAX_SOURCE:
        raise ValueError('Native Wiedergabe benötigt eine .pptx-Datei (max. 200 MB).')
    try:
        with zipfile.ZipFile(path) as deck:
            if any('vbaproject' in n.casefold() for n in deck.namelist()):
                raise ValueError('Makrohaltige Präsentationen werden nicht nativ geöffnet.')
            for name in ('[Content_Types].xml', 'ppt/presentation.xml'):
                if deck.getinfo(name).file_size > 2 * 1024**2:
                    raise ValueError('Ungültige PowerPoint-Struktur.')
            if b'macroenabled' in deck.read('[Content_Types].xml').lower():
                raise ValueError('Makrohaltige Präsentationen werden nicht nativ geöffnet.')
            root = ET.fromstring(deck.read('ppt/presentation.xml'))
            count = len(root.findall('./{*}sldIdLst/{*}sldId'))
    except (OSError, KeyError, zipfile.BadZipFile, ET.ParseError) as exc:
        raise ValueError('Ungültige oder beschädigte .pptx-Datei.') from exc
    if not 1 <= count <= MAX_SLIDES:
        raise ValueError(f'Erlaubt sind 1 bis {MAX_SLIDES} Folien.')
    return count

def import_native(path, home):
    path = Path(path).resolve()
    count = slide_count(path)
    base = Path(home) / 'native-presentations'
    base.mkdir(parents=True, exist_ok=True)
    target = base / ('Worship-' + uuid.uuid4().hex + '.pptx')
    try:
        shutil.copyfile(path, target)
        if slide_count(target) != count:
            raise ValueError('Präsentation wurde während des Imports verändert.')
    except Exception:
        target.unlink(missing_ok=True)
        raise
    return {'kind': 'native_presentation', 'title': path.stem, 'path': str(target), 'slide_count': count}

def native_slides(row):
    return [('', f'Folie {i+1}') for i in range(slide_count(row.get('path', '')))]

def native_preview_pages(row):
    """Optional stills, separate from the original playback package."""
    pages=row.get('preview_pages')
    if not isinstance(pages,list) or len(pages)!=row.get('slide_count') or not all(isinstance(p,str) and Path(p).is_file() for p in pages):
        return []
    return pages

def build_native_previews(row,home):
    from presentation_import import import_presentation,presentation_pages
    try:
        deck=import_presentation(row['path'],home)
        paths=presentation_pages(deck)
        if len(paths)!=slide_count(row['path']):
            shutil.rmtree(Path(paths[0]).parent,ignore_errors=True)
            raise ValueError('Die PDF-Vorschau enthält nicht alle Folien (z. B. ausgeblendete Folien).')
        return {'preview_pages':paths,'preview_error':''}
    except Exception as exc:
        # A preview error must not discard an otherwise valid native deck.
        return {'preview_pages':[],'preview_error':str(exc)[:400]}

# Locate only the uniquely named session copy; never close another Office document.
SCRIPT = r'''
on run argv
    set actionName to item 1 of argv
    set docName to item 2 of argv
    set docPath to item 3 of argv
    if actionName is not "start" and application "Microsoft PowerPoint" is not running then return "ended"
    tell application "Microsoft PowerPoint"
        if actionName is "start" then
            activate
            open POSIX file docPath
        end if
        set ownedDoc to missing value
        repeat with p in presentations
            if name of p is docName or (name of p & ".pptx") is docName then
                set ownedDoc to contents of p
                exit repeat
            end if
        end repeat
        if ownedDoc is missing value then
            if actionName is "stop" or actionName is "status" then return "ended"
            error "Worship Studio-Präsentation nicht gefunden"
        end if
        if actionName is "start" then
            run slide show slide show settings of ownedDoc
            -- Opening and starting Office can be asynchronous.
            repeat 30 times
                try
                    set showView to slide show view of slide show window of ownedDoc
                    set positionBefore to current show position of showView
                    exit repeat
                on error
                    delay 0.2
                end try
            end repeat
        else if actionName is "stop" then
            try
                exit slide show slide show view of slide show window of ownedDoc
            end try
            close ownedDoc saving no
            return "ended"
        end if
        try
            set showView to slide show view of slide show window of ownedDoc
            set positionBefore to current show position of showView
        on error
            if actionName is "status" then
                close ownedDoc saving no
                return "ended"
            end if
            error "Keine laufende Bildschirmpräsentation"
        end try
        if actionName is "next" then
            go to next slide showView
        else if actionName is "previous" then
            go to previous slide showView
        end if
        try
            return (slide index of slide of showView) as text
        on error
            try
                return (current show position of showView) as text
            on error
                return positionBefore as text
            end try
        end try
    end tell
end run
'''

class PowerPointSession:
    def __init__(self, row, home, runner=subprocess.run):
        self.row = row
        self.runner = runner
        self.count = len(native_slides(row))
        base = Path(home) / 'native-presentations' / 'sessions'
        base.mkdir(parents=True, exist_ok=True)
        self.path = base / ('Worship-' + uuid.uuid4().hex + '.pptx')
        shutil.copyfile(row['path'], self.path)
    def command(self, action):
        if action not in ('start', 'next', 'previous', 'status', 'stop'):
            raise ValueError('Unbekannter PowerPoint-Befehl.')
        try:
            result = self.runner(['/usr/bin/osascript', '-e', SCRIPT, action, self.path.name, str(self.path)],
                                 capture_output=True, text=True, timeout=30 if action == 'start' else 8)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ValueError('PowerPoint antwortet nicht. Bitte PowerPoint und macOS-Automation prüfen.') from exc
        if result.returncode:
            raise ValueError('PowerPoint konnte nicht gesteuert werden. Unter Systemeinstellungen → Datenschutz & Sicherheit → Automation den Zugriff erlauben.\n' + result.stderr.strip()[-450:])
        value = result.stdout.strip()
        if value == 'ended':
            self.path.unlink(missing_ok=True)
            return None
        try:
            index = int(value) - 1
        except ValueError as exc:
            raise ValueError('PowerPoint meldet keine gültige Folienposition.') from exc
        if not 0 <= index < self.count:
            raise ValueError('PowerPoint meldet eine ungültige Foliennummer.')
        return index
