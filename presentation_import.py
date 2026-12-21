"""Import presentation slides as static, locally cached high-resolution images."""
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

MAX_SLIDES=300
MAX_SOURCE=200*1024**2
MAX_CACHE=600*1024**2

def choose_presentation_mode(parent,name,suffix=None):
    """Ask before any conversion; only the main GUI thread calls this."""
    suffix=(suffix or Path(name).suffix).lower()
    if suffix not in ('.pptx','.ppt'):return 'images'
    import tkinter as tk
    from tkinter import ttk
    from native_powerpoint import powerpoint_available
    dialog=tk.Toplevel(parent)
    dialog.title('PowerPoint importieren');dialog.transient(parent)
    frame=ttk.Frame(dialog,padding=20);frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='Wie soll die Präsentation gespeichert werden?',font=('TkDefaultFont',14,'bold'),wraplength=550).pack(anchor='w')
    ttk.Label(frame,text=Path(name).name,wraplength=550).pack(anchor='w',pady=(4,16))
    result=[None]
    def select(mode):
        result[0]=mode;dialog.destroy()
    ttk.Button(frame,text='Als echte PowerPoint importieren',command=lambda:select('native'),
               state='normal' if suffix=='.pptx' else 'disabled',style='Accent.TButton').pack(fill='x')
    if suffix=='.ppt':
        explanation='Altes .ppt-Format: Bitte zuerst in PowerPoint als makrofreie .pptx speichern, um die Originalwiedergabe zu verwenden.'
    else:
        explanation='Die Originaldatei bleibt unverändert. PowerPoint selbst spielt Animationen, Übergänge, eingebettete Videos und Audio ab.'
        if not powerpoint_available():
            explanation+=' Für die Wiedergabe muss Microsoft PowerPoint (Desktopversion) installiert sein.'
    ttk.Label(frame,text=explanation,wraplength=550).pack(anchor='w',pady=(4,16))
    ttk.Button(frame,text='Als Folienbilder importieren',command=lambda:select('images')).pack(fill='x')
    ttk.Label(frame,text='Statische Bilder pro Folie, ohne Animationen, Übergänge oder Videos.',wraplength=550).pack(anchor='w',pady=(4,16))
    cancel=ttk.Button(frame,text='Abbrechen',command=dialog.destroy);cancel.pack(anchor='e')
    dialog.protocol('WM_DELETE_WINDOW',dialog.destroy);dialog.bind('<Escape>',lambda e:dialog.destroy())
    old_grab=parent.grab_current()
    dialog.update_idletasks();dialog.grab_set();cancel.focus_set()
    parent.wait_window(dialog)
    if old_grab is not None and old_grab.winfo_exists():old_grab.grab_set()
    return result[0]

def choose_file_modes(parent,paths):
    """Collect all decisions before launching any background import."""
    modes={}
    for path in paths[:30]:
        key=str(Path(path).resolve())
        if key in modes or Path(path).suffix.lower() not in ('.ppt','.pptx'):continue
        mode=choose_presentation_mode(parent,str(path))
        if mode is None:return None
        modes[key]=mode
    return modes

def import_with_mode(source,home,mode,static_import=None):
    """Native means the unmodified package, never a fallback to images."""
    if mode=='native':
        from native_powerpoint import import_native,build_native_previews
        row=import_native(source,home)
        row.update(build_native_previews(row,home))
    elif mode=='images':
        row=(static_import or import_presentation)(source,home)
    else:raise ValueError('Kein PowerPoint-Importmodus ausgewählt.')
    row['presentation_mode']=mode
    return row

def selected_presentation_importer(modes):
    def load(source,home):
        key=str(Path(source).resolve())
        if Path(source).suffix.lower() in ('.ppt','.pptx') and key not in modes:
            raise ValueError('PowerPoint-Importmodus wurde nicht bestätigt.')
        return import_with_mode(source,home,modes.get(key,'images'))
    return load

def libreoffice_path():
    for candidate in (shutil.which('soffice'),shutil.which('libreoffice'),
            '/Applications/LibreOffice.app/Contents/MacOS/soffice',
            str(Path(os.environ.get('ProgramFiles',r'C:\Program Files'))/'LibreOffice'/'program'/'soffice.exe'),
            str(Path(os.environ.get('ProgramFiles(x86)',r'C:\Program Files (x86)'))/'LibreOffice'/'program'/'soffice.exe')):
        if candidate and Path(candidate).is_file():return str(candidate)
    return None

def run_conversion(args,env=None,timeout=180):
    options={'capture_output':True,'text':True,'errors':'replace','timeout':timeout,'env':env}
    if sys.platform=='win32':options['creationflags']=subprocess.CREATE_NO_WINDOW
    result=subprocess.run(args,**options)
    if result.returncode:raise ValueError((result.stderr or result.stdout or 'Konvertierung fehlgeschlagen').strip()[-600:])

def open_powerpoint_document(path, runner=None, background=False):
    """Hand a user-selected document to Office via the normal macOS open service.

    Never read or write another application's private container. The OS remains
    responsible for file access and Automation permission decisions.
    """
    args=['/usr/bin/open']
    if background:args.append('-g')
    args.extend(['-a','Microsoft PowerPoint',str(Path(path).absolute())])
    try:
        result=(runner or subprocess.run)(args,capture_output=True,text=True,timeout=15)
    except (OSError,subprocess.TimeoutExpired) as exc:
        raise ValueError('PowerPoint konnte die Datei nicht rechtzeitig öffnen. Bitte offene macOS- oder PowerPoint-Dialoge prüfen.') from exc
    if result.returncode:
        raise ValueError('PowerPoint konnte die Datei nicht öffnen. '+(result.stderr or '').strip()[-450:])

def convert_powerpoint(source,work):
    """Use installed software only; never modify the original presentation."""
    work=Path(work)
    copy=work/('Worship-'+uuid.uuid4().hex+source.suffix.lower())
    shutil.copyfile(source,copy)
    pdf=copy.with_suffix('.pdf')
    errors=[]
    office=libreoffice_path()
    if office:
        try:
            run_conversion([office,'-env:UserInstallation='+ (work/'lo-profile').as_uri(),
                '--headless','--nologo','--nodefault','--norestore','--convert-to','pdf','--outdir',str(work),str(copy)])
            if pdf.is_file() and pdf.stat().st_size:return pdf
            errors.append('LibreOffice hat keine PDF-Datei erstellt.')
        except (OSError,ValueError,subprocess.TimeoutExpired) as e:errors.append(str(e))
    if sys.platform=='win32':
        # The source is passed via environment variables, not interpolated into script.
        # Disable macros before opening and close only the imported copy.
        script=r'''
$ErrorActionPreference = 'Stop'
$app = $null
$doc = $null
$oldSecurity = $null
try {
    $app = New-Object -ComObject PowerPoint.Application
    $oldSecurity = $app.AutomationSecurity
    $app.AutomationSecurity = 3
    $doc = $app.Presentations.Open($env:WORSHIP_PPT, -1, 0, 0)
    $doc.SaveAs($env:WORSHIP_PDF, 32)
} finally {
    if ($null -ne $doc) { try { $doc.Close() } catch {} }
    if ($null -ne $oldSecurity) { try { $app.AutomationSecurity = $oldSecurity } catch {} }
}
'''
        try:
            env=dict(os.environ,WORSHIP_PPT=str(copy),WORSHIP_PDF=str(pdf))
            run_conversion(['powershell.exe','-NoProfile','-NonInteractive','-Command',script],env)
            if pdf.is_file() and pdf.stat().st_size:return pdf
            errors.append('PowerPoint hat keine PDF-Datei erstellt.')
        except (OSError,ValueError,subprocess.TimeoutExpired) as e:errors.append(str(e))
    elif sys.platform=='darwin' and copy.suffix=='.pptx' and any(
            (base/'Microsoft PowerPoint.app').is_dir() for base in (Path('/Applications'),Path.home()/'Applications')):
        # Only macro-free Open XML files are sent to the Mac automation route.
        import zipfile
        try:
            with zipfile.ZipFile(copy) as z:
                if any('vbaproject' in n.casefold() for n in z.namelist()):
                    raise ValueError('Makrohaltige Präsentationen bitte als PDF exportieren.')
                if b'macroenabled' in z.read('[Content_Types].xml').lower():
                    raise ValueError('Makrohaltige Präsentationen bitte als PDF exportieren.')
            script=r'''
on run argv
    set targetFile to POSIX file (item 1 of argv)
    set expectedName to item 2 of argv
    set expectedStem to text 1 thru -6 of expectedName
    tell application "Microsoft PowerPoint"
        set matchedName to missing value
        repeat 40 times
            if (count presentations) > 0 then
                set openNames to (get name of every presentation)
                repeat with nameItem in openNames
                    set candidateName to (contents of nameItem) as text
                    if candidateName is expectedName or candidateName is expectedStem then
                        set matchedName to candidateName
                        exit repeat
                    end if
                end repeat
            end if
            if matchedName is not missing value then exit repeat
            delay 0.25
        end repeat
        if matchedName is missing value then error "Importdatei nicht gefunden"
        set importedDocument to a reference to presentation matchedName
        try
            save importedDocument in targetFile as save as PDF
        on error errMsg number errNum
            try
                close importedDocument saving no
            end try
            error errMsg number errNum
        end try
        close importedDocument saving no
    end tell
end run
'''
            # The work directory is owned by Worship Studio. LaunchServices
            # opens the copy just as when the user opens a document in Finder.
            open_powerpoint_document(copy,background=True)
            run_conversion(['/usr/bin/osascript','-e',script,str(pdf),copy.name],timeout=45)
            if pdf.is_file() and pdf.stat().st_size:return pdf
            errors.append('PowerPoint hat keine PDF-Datei erstellt.')
        except subprocess.TimeoutExpired:
            errors.append('PowerPoint antwortet bei der Vorschau nicht rechtzeitig. Bitte offene macOS- oder PowerPoint-Dialoge prüfen.')
        except (OSError,ValueError,KeyError,zipfile.BadZipFile) as e:errors.append(str(e))
    detail=('\n\n'+errors[-1]) if errors else ''
    raise ValueError('PowerPoint-Import benötigt lokal installiertes PowerPoint oder LibreOffice. Alternativ die Präsentation als PDF speichern und diese importieren.'+detail)

def render_pdf(pdf,destination):
    import pypdfium2 as pdfium
    document=pdfium.PdfDocument(str(pdf))
    paths=[];total=0
    try:
        if not 1<=len(document)<=MAX_SLIDES:raise ValueError(f'Erlaubt sind 1 bis {MAX_SLIDES} Folien.')
        for i in range(len(document)):
            page=document[i]
            try:
                w,h=page.get_size()
                if min(w,h)<=0:raise ValueError('Ungültige Foliengröße.')
                bitmap=page.render(scale=1920/max(w,h))
                try:
                    image=bitmap.to_pil().convert('RGB')
                    target=destination/f'{i+1:04d}.png'
                    image.save(target,format='PNG')
                    total+=target.stat().st_size
                    if total>MAX_CACHE:raise ValueError('Präsentation überschreitet das Speicherlimit.')
                    paths.append(target)
                finally:bitmap.close()
            finally:page.close()
    finally:document.close()
    return paths

def import_presentation(source,data_home,converter=None):
    """All-or-nothing import, with persisted image files independent of the source."""
    source=Path(source).resolve()
    if source.suffix.lower() not in ('.ppt','.pptx','.pdf'):
        raise ValueError('Bitte eine .pptx-, .ppt- oder PDF-Datei auswählen.')
    if not source.is_file() or source.stat().st_size>MAX_SOURCE:
        raise ValueError('Datei fehlt oder überschreitet 200 MB.')
    base=Path(data_home)/'presentations';base.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='import-',dir=base) as temp:
        work=Path(temp);output=work/'slides';output.mkdir()
        pdf=source if source.suffix.lower()=='.pdf' else (converter or convert_powerpoint)(source,work)
        paths=render_pdf(pdf,output)
        dest=base/uuid.uuid4().hex
        output.rename(dest)
        return {'kind':'presentation','title':source.stem,'source_name':source.name,
                'pages':[str(dest/p.name) for p in paths]}

def presentation_pages(row):
    pages=row.get('pages')
    if not isinstance(pages,list) or not 1<=len(pages)<=MAX_SLIDES or any(not isinstance(p,str) or not Path(p).is_file() for p in pages):
        raise ValueError('Präsentationsfolien fehlen. Bitte die Präsentation erneut importieren.')
    return pages
