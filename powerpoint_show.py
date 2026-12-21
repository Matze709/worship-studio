"""Create a disposable, native PowerPoint Show package without rasterizing it."""
import copy
import posixpath
import shutil
import zipfile
from xml.dom import minidom
from xml.parsers.expat import ExpatError
from pathlib import Path

CONTENT_NS='http://schemas.openxmlformats.org/package/2006/content-types'
REL_NS='http://schemas.openxmlformats.org/package/2006/relationships'
OFFICE_REL='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
PRESENTATION_NS='http://schemas.openxmlformats.org/presentationml/2006/main'
MAIN_TYPE='application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml'
SHOW_TYPE='application/vnd.openxmlformats-officedocument.presentationml.slideshow.main+xml'
PROPS_TYPE='application/vnd.openxmlformats-officedocument.presentationml.presProps+xml'
MAIN='ppt/presentation.xml'
RELS='ppt/_rels/presentation.xml.rels'
DEFAULT_PROPS='ppt/presProps.xml'
MAX_XML=2*1024**2
MAX_EXPANDED=1024**3

def parse_part(package,name):
    if package.getinfo(name).file_size>MAX_XML:
        raise ValueError('PowerPoint-Einstellungen sind zu groß.')
    raw=package.read(name)
    if b'<!DOCTYPE' in raw.replace(b'\x00',b'').upper():
        raise ValueError('PowerPoint enthält eine nicht unterstützte XML-Dokumenttypdefinition.')
    return minidom.parseString(raw)

def new_part(namespace,root_name):
    doc=minidom.getDOMImplementation().createDocument(namespace,root_name,None)
    root=doc.documentElement
    root.setAttribute('xmlns'+(':'+root.prefix if root.prefix else ''),namespace)
    return doc

def children(parent,local=None):
    return [x for x in parent.childNodes if x.nodeType==x.ELEMENT_NODE and
            x.namespaceURI==parent.namespaceURI and (local is None or x.localName==local)]

def child(doc,parent,name):
    return doc.createElementNS(parent.namespaceURI,(parent.prefix+':' if parent.prefix else '')+name)

def set_override(doc,part,content_type):
    root=doc.documentElement
    matches=[x for x in children(root,'Override') if x.getAttribute('PartName')=='/'+part]
    if len(matches)>1:raise ValueError('Mehrdeutige PowerPoint-Dateistruktur.')
    element=matches[0] if matches else child(doc,root,'Override')
    element.setAttribute('PartName','/'+part)
    element.setAttribute('ContentType',content_type)
    if not matches:root.appendChild(element)

def hold_final_slide(package,rels,show,updates):
    """Return (physical last slide, custom-show position, needs native clicks).

    PowerPoint's advClick=0 also suppresses ordinary click-triggered builds.
    Preserve it on slides with timing/media or repeated custom-show entries.
    Only a definitely static terminal slide can safely disable click advance.
    """
    doc=parse_part(package,MAIN)
    root=doc.documentElement
    lists=children(root,'sldIdLst')
    ids=children(lists[0],'sldId') if lists else []
    def rid(element):
        return next((a.value for a in element.attributes.values()
                     if a.localName=='id' and (a.namespaceURI or '').endswith('/relationships')), '')
    links={e.getAttribute('Id'):e for e in children(rels.documentElement,'Relationship')
           if e.getAttribute('Type').endswith('/slide') and e.getAttribute('TargetMode').lower()!='external'}
    indexed=list(enumerate(ids,1))
    custom_position=0
    ranges=children(show,'sldRg')
    customs=children(show,'custShow')
    if ranges:
        start,end=int(ranges[0].getAttribute('st')),int(ranges[0].getAttribute('end'))
        indexed=indexed[max(0,start-1):end]
    elif customs:
        custom_lists=children(root,'custShowLst')
        selected=next((x for x in children(custom_lists[0],'custShow')
                       if x.getAttribute('id')==customs[0].getAttribute('id')),None) if custom_lists else None
        if selected is not None:
            by_rid={rid(e):(i,e) for i,e in indexed}
            slide_lists=children(selected,'sldLst')
            indexed=[by_rid[rid(e)] for e in children(slide_lists[0],'sld') if rid(e) in by_rid] if slide_lists else []
            custom_position=len(indexed)
    for index,element in reversed(indexed):
        link=links.get(rid(element))
        if link is None:
            # Some old/minimal files have no resolvable slide relationship.
            # The live command boundary remains available without rewriting it.
            return index,custom_position,True
        target=link.getAttribute('Target')
        name=posixpath.normpath(target.lstrip('/') if target.startswith('/') else posixpath.join('ppt',target))
        if not name.startswith('ppt/') or name not in package.namelist():
            return index,custom_position,True
        if package.getinfo(name).file_size>MAX_XML:
            return index,custom_position,True
        slide=parse_part(package,name)
        sld=slide.documentElement
        if sld.localName!='sld':return index,custom_position,True
        if not customs and sld.getAttribute('show') in ('0','false'):
            continue
        transitions=list(sld.getElementsByTagNameNS(sld.namespaceURI,'transition'))
        needs_clicks=bool(sld.getElementsByTagNameNS(sld.namespaceURI,'timing'))
        repeated=sum(1 for i,_ in indexed if i==index)>1
        if repeated:
            # One package part can occur earlier in a custom show as well.
            return index,custom_position,True
        if not transitions and needs_clicks:
            return index,custom_position,True
        if not transitions:
            transition=child(slide,sld,'transition')
            later=next((e for e in children(sld) if e.localName in ('timing','extLst')),None)
            sld.insertBefore(transition,later)
            transitions=[transition]
        for transition in transitions:
            if not needs_clicks:transition.setAttribute('advClick','0')
            if transition.hasAttribute('advTm'):transition.removeAttribute('advTm')
        updates[name]=slide.toxml(encoding='UTF-8')
        return index,custom_position,needs_clicks
    return len(ids),0,True

def make_powerpoint_show(source,destination,use_timings=None,hold_last=False):
    """Prepare a disposable show. Never modify the original PPTX.

    With hold_last, only terminal slide-advance settings and loop mode are
    additionally changed; its actual effects, animation timing and media stay.
    """
    source,destination=Path(source),Path(destination)
    if source.resolve()==destination.resolve():raise ValueError('Die Originalpräsentation darf nicht überschrieben werden.')
    try:
        with zipfile.ZipFile(source) as src:
            infos=src.infolist();names=set(src.namelist())
            if len(names)!=len(infos) or len(infos)>20000 or sum(i.file_size for i in infos)>MAX_EXPANDED:
                raise ValueError('PowerPoint-Datei ist zu groß oder hat eine mehrdeutige Struktur.')
            if any(n.lower().startswith('_xmlsignatures/') for n in names):
                raise ValueError('Signierte PowerPoint-Datei: bitte eine unsignierte Kopie für die Live-Wiedergabe verwenden.')
            if any('vbaproject' in n.lower() for n in names):
                raise ValueError('Makrohaltige PowerPoint-Dateien werden nicht geöffnet.')
            content=parse_part(src,'[Content_Types].xml')
            root=content.documentElement
            main=[e for e in children(root,'Override') if e.getAttribute('PartName')=='/'+MAIN]
            if len(main)!=1 or main[0].getAttribute('ContentType')!=MAIN_TYPE:
                raise ValueError('Ungültiger oder nicht unterstützter PowerPoint-Dateityp.')
            main[0].setAttribute('ContentType',SHOW_TYPE)
            rels=parse_part(src,RELS) if RELS in names else new_part(REL_NS,'Relationships')
            relroot=rels.documentElement
            links=[e for e in children(relroot,'Relationship') if e.getAttribute('Type').endswith('/presProps')]
            if len(links)>1:raise ValueError('Mehrdeutige PowerPoint-Präsentationseinstellungen.')
            if links:
                rel=links[0];target=rel.getAttribute('Target')
                if rel.getAttribute('TargetMode').lower()=='external' or not target:
                    raise ValueError('Ungültige PowerPoint-Präsentationseinstellungen.')
                props_name=posixpath.normpath(target.lstrip('/') if target.startswith('/') else posixpath.join('ppt',target))
                if props_name not in names or not props_name.startswith('ppt/'):
                    raise ValueError('PowerPoint-Präsentationseinstellungen fehlen.')
            else:
                props_name=DEFAULT_PROPS
                rel=child(rels,relroot,'Relationship')
                ids={e.getAttribute('Id') for e in children(relroot,'Relationship')}
                rid='rIdWorshipStudioPresProps'
                while rid in ids:rid+='X'
                rel.setAttribute('Id',rid)
                # Reuse the strict/transitional relationship family already present.
                family=next((e.getAttribute('Type').rsplit('/',1)[0] for e in children(relroot,'Relationship') if e.getAttribute('Type').endswith('/slide')),OFFICE_REL)
                rel.setAttribute('Type',family+'/presProps')
                rel.setAttribute('Target','presProps.xml')
                relroot.appendChild(rel)
            if props_name in names:
                props=parse_part(src,props_name)
            else:
                main_doc=parse_part(src,MAIN)
                props=new_part(main_doc.documentElement.namespaceURI or PRESENTATION_NS,'p:presentationPr')
            prop_root=props.documentElement
            if prop_root.localName!='presentationPr':raise ValueError('Ungültige PowerPoint-Präsentationseinstellungen.')
            shows=children(prop_root,'showPr')
            if len(shows)>1:raise ValueError('Mehrdeutige PowerPoint-Wiedergabeeinstellungen.')
            show=shows[0] if shows else child(props,prop_root,'showPr')
            if not shows:
                later=next((e for e in children(prop_root) if e.localName in ('clrMru','extLst')),None)
                prop_root.insertBefore(show,later)
            # Window mode avoids the two-display Presenter View. Only the
            # live operator's choice overrides automatic slide advance.
            # Animation, narration and per-slide transitions stay intact.
            if use_timings is not None:show.setAttribute('useTimings','1' if use_timings else '0')
            for element in children(show):
                if element.localName in ('present','browse','kiosk'):show.removeChild(element)
            browse=child(props,show,'browse');browse.setAttribute('showScrollbar','0')
            show.insertBefore(browse,show.firstChild)
            set_override(content,props_name,PROPS_TYPE)
            updates={'[Content_Types].xml':content.toxml(encoding='UTF-8'),
                     props_name:props.toxml(encoding='UTF-8')}
            terminal=None
            if hold_last:
                show.setAttribute('loop','0')
                terminal=hold_final_slide(src,rels,show,updates)
                updates[props_name]=props.toxml(encoding='UTF-8')
            if not links:updates[RELS]=rels.toxml(encoding='UTF-8')
            with zipfile.ZipFile(destination,'w',compression=zipfile.ZIP_DEFLATED) as out:
                for info in infos:
                    if info.filename in updates:
                        out.writestr(copy.copy(info),updates.pop(info.filename))
                    else:
                        with src.open(info) as inp,out.open(copy.copy(info),'w') as dst:shutil.copyfileobj(inp,dst,1024*1024)
                for name,data in updates.items():out.writestr(name,data)
            return terminal
    except (OSError,KeyError,zipfile.BadZipFile,ExpatError) as exc:
        destination.unlink(missing_ok=True)
        raise ValueError('PowerPoint-Show konnte nicht aus der Präsentation erstellt werden.') from exc
    except Exception:
        destination.unlink(missing_ok=True)
        raise
