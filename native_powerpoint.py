"""Native, macro-free PowerPoint playback. Office owns the actual slideshow."""
import re
import shutil
import subprocess
import sys
import uuid
import zipfile
import threading
import time
from collections import deque
from datetime import datetime
from powerpoint_show import make_powerpoint_show
from pathlib import Path
from xml.etree import ElementTree as ET

from presentation_import import MAX_SOURCE, MAX_SLIDES, open_powerpoint_document

def powerpoint_available():
    if sys.platform=='win32':
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT,r'PowerPoint.Application\CLSID'):
                return bool(shutil.which('powershell.exe'))
        except OSError:
            return False
    return sys.platform == 'darwin' and any(
        (base / 'Microsoft PowerPoint.app').is_dir()
        for base in (Path('/Applications'), Path.home() / 'Applications'))

def slide_count(path, session_show=False):
    path = Path(path)
    if path.suffix.lower() != ('.ppsx' if session_show else '.pptx') or not path.is_file() or path.stat().st_size > MAX_SOURCE:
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

# PowerPoint opens a real .ppsx show through LaunchServices. AppleScript
# only locates/control the existing uniquely named show; it NEVER starts one.
PENDING = 'pending'
MISSING = 'missing'
APP_CLOSED = 'app-closed'
IDLE_DOCUMENT = 'idle-document'
SHOW_ENDED = 'show-ended'
SCRIPT = r'''
on run argv
    set actionName to item 1 of argv
    set docName to item 2 of argv
    set docStem to text 1 thru -6 of docName
    set terminalIndex to (item 3 of argv) as integer
    set customEndPosition to (item 4 of argv) as integer
    set terminalNeedsClicks to ((item 5 of argv) is "1")
    if actionName is "start" then
        -- Give LaunchServices and the native show time to initialize before
        -- sending any Apple Events to Office.
        delay 1.5
        repeat 40 times
            if application "Microsoft PowerPoint" is running then exit repeat
            delay 0.25
        end repeat
    end if
    if application "Microsoft PowerPoint" is not running then return "app-closed"
    tell application "Microsoft PowerPoint"
        set lookupAttempts to 1
        if actionName is "start" then set lookupAttempts to 40
        set ownedWindow to missing value
        set matchedName to missing value
        repeat lookupAttempts times
            if application "Microsoft PowerPoint" is not running then return "app-closed"
            -- PPSX can have a slideshow window even without an editor window.
            -- Match by this session's unique document name, never by focus.
            set windowCount to count slide show windows
            repeat with showIndex from 1 to windowCount
                try
                    set windowNumber to showIndex as integer
                    set candidateName to (get name of presentation of slide show window windowNumber) as text
                    if candidateName is docName or candidateName is docStem or candidateName is (docStem & ".pptx") then
                        set ownedWindow to a reference to slide show window windowNumber
                        exit repeat
                    end if
                end try
            end repeat
            if ownedWindow is not missing value then exit repeat
            if (count presentations) > 0 then
                set openNames to (get name of every presentation)
                repeat with nameItem in openNames
                    set candidateName to (contents of nameItem) as text
                    if candidateName is docName or candidateName is docStem or candidateName is (docStem & ".pptx") then
                        set matchedName to candidateName
                        try
                            set ownedWindow to slide show window of presentation matchedName
                        end try
                        exit repeat
                    end if
                end repeat
            end if
            if ownedWindow is not missing value then exit repeat
            if actionName is "start" then delay 0.25
        end repeat
        if actionName is "stop" then
            if ownedWindow is not missing value then
                try
                    exit slide show slide show view of ownedWindow
                end try
            end if
            -- Exiting a PPSX often closes its document or the application.
            -- Do not accidentally relaunch Office during cleanup.
            if application "Microsoft PowerPoint" is not running then return "ended"
            if (count presentations) > 0 then
                set openNames to (get name of every presentation)
                repeat with nameItem in openNames
                    set candidateName to (contents of nameItem) as text
                    if candidateName is docName or candidateName is docStem or candidateName is (docStem & ".pptx") then
                        set ownedDoc to a reference to presentation candidateName
                        close ownedDoc saving no
                        exit repeat
                    end if
                end repeat
            end if
            return "ended"
        end if
        if ownedWindow is missing value then
            if actionName is "status" and matchedName is not missing value then return "idle-document"
            if actionName is "status" and matchedName is missing value and windowCount is 0 then return "missing"
            if actionName is "start" or actionName is "status" then return "pending"
            error "PowerPoint-Bildschirmpräsentation noch nicht erreichbar"
        end if
        set positionBefore to missing value
        try
            set showView to slide show view of ownedWindow
            set candidatePosition to current show position of showView
            if candidatePosition is not missing value and candidatePosition > 0 then set positionBefore to candidatePosition
        end try
        if positionBefore is missing value then
            if actionName is "start" or actionName is "status" then return "pending"
            error "PowerPoint-Folienstatus noch nicht erreichbar"
        end if
        -- Bounds are sent until the first placement attempt succeeds.
        set placementWarning to false
        if (count argv) >= 9 then
            try
                set left position of ownedWindow to (item 6 of argv) as integer
                set top of ownedWindow to (item 7 of argv) as integer
                set width of ownedWindow to (item 8 of argv) as integer
                set height of ownedWindow to (item 9 of argv) as integer
                set targetX to (item 6 of argv) as integer
                set targetY to (item 7 of argv) as integer
                set actualX to left position of ownedWindow
                set actualY to top of ownedWindow
                if actualX < targetX - 100 or actualX > targetX + 100 or actualY < targetY - 100 or actualY > targetY + 100 then set placementWarning to true
            on error
                set placementWarning to true
            end try
        end if
        -- Re-read the actual Office slide for every navigation command.
        -- A Tk-side cached index can be stale after a native click or a build.
        set heldAtEnd to false
        if actionName is "next" or actionName is "status" then
            set indexBefore to positionBefore
            try
                set indexBefore to slide index of slide of showView
            end try
            if customEndPosition > 0 then
                set heldAtEnd to (positionBefore >= customEndPosition)
            else
                set heldAtEnd to (indexBefore >= terminalIndex)
            end if
            -- The Mac Office dictionary does not expose a portable click
            -- counter. Never block the animation sequence on the last slide.
            if terminalNeedsClicks then set heldAtEnd to false
            if actionName is "next" and not heldAtEnd then go to next slide showView
        else if actionName is "previous" then
            go to previous slide showView
        end if
        set positionAfter to missing value
        try
            set positionAfter to (slide index of slide of showView) as text
        on error
            try
                set positionAfter to (current show position of showView) as text
            end try
        end try
        if positionAfter is missing value then return "pending"
        if heldAtEnd then set positionAfter to "held:" & positionAfter
        if placementWarning then return "placement-warning:" & positionAfter
        return positionAfter
    end tell
end run
'''

class PowerPointSession:
    def __init__(self, row, home, runner=subprocess.run, bounds=None, platform=None):
        self.row = row
        self.runner = runner
        self.platform = platform or sys.platform
        # No file access here: the UI creates the session on the Tk thread.
        # Preparation and all Office commands run on its worker thread.
        self.count = 0
        self.source = row['path']
        self.use_timings=bool(row.get('native_use_timings',False))
        base = Path(home) / 'native-presentations' / 'sessions'
        self.path = base / ('Worship-' + uuid.uuid4().hex + '.ppsx')
        self.bounds = tuple(int(bounds[k]) for k in ('x','y','width','height')) if bounds else None
        if self.bounds and min(self.bounds[2:])<100:raise ValueError('Ungültige PowerPoint-Ausgabegröße.')
        self.window_handle = None
        self.placement_warning = False
        self.placement_attempted = False
        self.log_path = base.parent / 'powerpoint-live.log'
        self.events = deque(maxlen=150)
        self.event_lock = threading.Lock()
        self.prepared = False
        self.open_requested = False
        self.open_dispatched = False
        self.missing_polls = 0
        self.idle_polls = 0
        self.last_index = None
        self.held_at_end = False
        self.terminal_index = 0
        self.custom_end_position = 0
        self.terminal_needs_clicks = True

    def prepare(self):
        if self.prepared:return
        try:
            self.count = slide_count(self.source)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            terminal=make_powerpoint_show(self.source,self.path,use_timings=self.use_timings,hold_last=True)
            self.terminal_index,self.custom_end_position,self.terminal_needs_clicks=terminal or (self.count,0,True)
            if slide_count(self.path,session_show=True) != self.count:
                raise ValueError('Präsentation wurde während der Vorbereitung verändert.')
        except OSError as exc:
            try:self.path.unlink(missing_ok=True)
            except OSError:pass
            raise ValueError('PowerPoint-Datei konnte nicht im Worship-Studio-Arbeitsordner vorbereitet werden. Bitte Dateizugriff und freien Speicher prüfen.') from exc
        except Exception:
            try:self.path.unlink(missing_ok=True)
            except OSError:pass
            raise
        self.prepared = True

    def record_event(self,event):
        # UI callbacks may add a reason here without doing any disk access.
        with self.event_lock:
            self.events.append(datetime.now().astimezone().isoformat(timespec='milliseconds')+' '+str(event).replace('\n',' ')[:700])

    def flush_log(self):
        try:
            self.log_path.parent.mkdir(parents=True,exist_ok=True)
            with self.event_lock:content='\n'.join(self.events)+'\n'
            self.log_path.write_text(content,encoding='utf-8')
        except OSError:pass # Diagnostics must never interrupt the slide show.

    def command(self, action):
        start=time.monotonic()
        self.record_event('Befehl '+action)
        try:
            result=self._command(action)
            self.record_event(f'Ergebnis {action}: {result!r} ({time.monotonic()-start:.2f}s)')
            return result
        except Exception as exc:
            detail=str(exc).replace(str(self.path),'<Sitzungskopie>').replace(str(self.source),'<Original>')
            self.record_event(f'Fehler {action}: {detail}')
            raise
        finally:self.flush_log()

    def _command(self, action):
        if action not in ('start', 'next', 'previous', 'status', 'stop'):
            raise ValueError('Unbekannter PowerPoint-Befehl.')
        if action == 'start':
            self.missing_polls = 0
            self.prepare()
            # Use the normal system document-open event rather than accessing
            # the Office sandbox or asking Office to open an arbitrary path.
            if not self.open_dispatched and self.platform!='win32':
                self.open_requested = True
                self.record_event('LaunchServices öffnet native PPSX im Einzelfenster; automatische Folienwechsel: '+('an' if self.use_timings else 'aus'))
                open_powerpoint_document(self.path,runner=self.runner)
                self.open_dispatched = True
        elif not self.open_requested:
            if action == 'stop':
                # There may be no file at all (or its directory was denied).
                try:self.path.unlink(missing_ok=True)
                except OSError:pass
                return None
            raise ValueError('PowerPoint wurde noch nicht gestartet.')
        try:
            args=['/usr/bin/osascript','-e',SCRIPT,action,self.path.name,
                  str(self.terminal_index),str(self.custom_end_position),str(int(self.terminal_needs_clicks))]
            placing=bool(self.bounds and not self.placement_attempted and action in ('start','status'))
            if placing:args.extend(map(str,self.bounds))
            if self.platform=='win32':
                from windows_powerpoint import command_arguments
                args, options=command_arguments(self.path, action, self.terminal_index,
                    self.custom_end_position, self.bounds if placing else None)
                if action=='start':self.open_requested=True
                result=self.runner(args,**options)
                if action=='start' and not result.returncode:self.open_dispatched=True
            else:
                result = self.runner(args,capture_output=True,text=True,timeout=60 if action == 'start' else 8)
        except (OSError, subprocess.TimeoutExpired) as exc:
            self.missing_polls = 0
            raise ValueError('PowerPoint antwortet nicht rechtzeitig. Bitte offene PowerPoint-Dialoge prüfen und erneut versuchen.') from exc
        if result.returncode:
            self.missing_polls = 0
            detail = result.stderr.strip() or 'Keine weitere Fehlermeldung von PowerPoint.'
            # Only actual Apple Events authorization failures should advise changing privacy settings.
            if self.platform!='win32' and (re.search(r'(?<!\d)-1743(?!\d)', detail) or 'not authorized' in detail.casefold()):
                message = ('PowerPoint-Automation wurde von macOS verweigert. Unter Systemeinstellungen → '
                           'Datenschutz & Sicherheit → Automation den Zugriff für Worship Studio erlauben.')
            elif re.search(r'(?<!\d)-2763(?!\d)', detail):
                message = ('PowerPoint hat bei der Dokument- oder Folienabfrage kein Ergebnis geliefert. '
                           'Bitte offene PowerPoint-Dialoge schließen und erneut versuchen.')
            else:
                message = {'start': 'PowerPoint konnte die Bildschirmpräsentation nicht starten.',
                           'status': 'PowerPoint konnte den Präsentationsstatus nicht ermitteln.',
                           'next': 'PowerPoint konnte nicht weiterschalten.',
                           'previous': 'PowerPoint konnte nicht zurückschalten.',
                           'stop': 'PowerPoint konnte die Präsentation nicht beenden.'}[action]
            raise ValueError(message + '\n' + detail[-450:])
        value = result.stdout.strip()
        if self.platform == "win32":
            match = re.match(r"^window:(\d+):", value)
            if match:
                self.window_handle = int(match.group(1))
                value = value[match.end():]
        if value == APP_CLOSED:
            try:self.path.unlink(missing_ok=True)
            except OSError:self.record_event('Temporäre Sitzungsdatei konnte nicht entfernt werden')
            return None if action=='stop' else APP_CLOSED
        placement_failed=value.startswith('placement-warning:')
        if placement_failed:
            self.placement_warning=True
            self.placement_attempted=False
            self.record_event('Fensterposition von PowerPoint nicht bestätigt')
            value=value.split(':',1)[1]
        if value == IDLE_DOCUMENT and action == 'status':
            # A native Escape / keyboard advance can leave the editor open.
            # An open document is normal during launch, not after confirmed
            # playback. Wait for two observations to avoid closing on a glitch.
            self.idle_polls += 1
            if self.last_index is not None and self.idle_polls >= 2:
                return SHOW_ENDED
            return PENDING
        self.idle_polls = 0
        if value == MISSING and action == 'status':
            # Wait for consecutive successful document-list queries before
            # considering a manually closed document gone. Never close it here.
            self.missing_polls += 1
            if self.missing_polls < 3:return PENDING
            value = 'ended'
        else:
            self.missing_polls = 0
        if value == PENDING:
            return PENDING
        if value == SHOW_ENDED:return SHOW_ENDED
        if value == 'ended':
            self.path.unlink(missing_ok=True)
            return None
        held=value.startswith('held:')
        if held:value=value.split(':',1)[1]
        try:
            index = int(value) - 1
        except ValueError as exc:
            raise ValueError('PowerPoint meldet keine gültige Folienposition.') from exc
        if not 0 <= index < self.count:
            if (action in ('status','next') and index>=self.count
                    and self.last_index is not None and self.last_index+1==self.terminal_index):
                return SHOW_ENDED
            if action in ('start','status'):return PENDING
            raise ValueError('PowerPoint meldet eine ungültige Foliennummer.')
        self.last_index=index
        self.held_at_end=held or (not self.terminal_needs_clicks and not self.custom_end_position and index+1==self.terminal_index)
        if placing and not placement_failed:
            self.placement_attempted=True
            self.placement_warning=False
        return index
