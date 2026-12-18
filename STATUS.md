# Worship Studio – interne Testversion

Privater, eigenständiger Quellcode. Keine Originalprogramme, Lied- oder Bibeltexte im Repository.

## Neu in 0.17.14
- Hinzufügen → Vorlagen → Wochenplan: acht Spalten vom Eröffnungssonntag („Heute“) bis zum nächsten Sonntag, automatischer Datumsbereich über ISO-Jahr und KW (auch Jahreswechsel), Uhrzeiten, Termine pro Wochentag und separate bevorstehende Termine mit Datum. Chronologische Sortierung, drei Termine pro Tag und zwei bevorstehende Termine je Folie; weitere Termine werden auf Folgefolien verteilt. Optional Rhythmus gerade/ungerade KW filtern, standardmäßig alle anzeigen wie in der Vorlage. Layout auf Basis der bereitgestellten PowerPoint mit Logo-Wasserzeichen und farblich abgesetzten Bereichen. Historische Mustertermine aus 2025 können ausdrücklich übernommen werden, werden nicht automatisch als aktuelle Termine angezeigt. Wiederverwendbare Standardvorlage, Vorschau, Kacheln, Live-Ausgabe, Rückgängig und Ausgabeauswahl wie bei den bestehenden Vorlagen. Installer nur auf Aufforderung.

## Neu in 0.17.13
- Hinzufügen → Vorlagen: Geburtstage und Gebetsanliegen als eigenständig bearbeitbare Ablaufpositionen. Die ursprüngliche EFK-Gestaltung mit Logo und Geburtstagsmotiv aus der bereitgestellten Vorlage ist der Startpunkt; keine Personendaten aus der PowerPoint-Datei werden übernommen. Datum, Namen, Anliegen, Texte, Bibelvers, Farben, Logo und Motiv sind direkt editierbar. Geburtstage automatisch sortiert, bis zu fünf pro Folie; Gebetsanliegen drei pro Folie oder einzeln, manuell sortierbar. Gemeinsames 16:9-Layout für Editor, Kacheln, Vorschau und Live-Ausgabe; Medien sind im Ablauf eingebettet. Bestehende Bildschirmzuordnung und Rückgängig-Funktion bleiben nutzbar. Standardvorlagen können explizit mit Inhalten gespeichert oder zurückgesetzt werden, ohne bestehende Abläufe oder laufende Ausgaben zu ändern. Keine allgemeine PowerPoint-Bearbeitung. Installer bleibt manuell.

## Neu in 0.17.12
- Bildregie: „Bild entfernen“ je Vers setzt einen expliziten Stopp der Bildvererbung. Bildausgaben werden schwarz, kombinierte Bild-/Textausgaben zeigen nur Liedtext einschließlich nächster Liedfolie. Nachfolgende Verse mit „Vorheriges Bild“ bleiben bildfrei bis zur nächsten Bildzuordnung. Andere direkt zugeordnete Verse und Bilddateien bleiben erhalten. Speichern und Rückgängig berücksichtigen den neuen Zustand. Installer weiterhin nur manuell.

## Neu in 0.17.11
Windows-GUI-Regression: reale Map-/Resize-Ereignisse werden beim Testen der Präsentationsfläche abgewartet; bei Fensteranzeige wird der gespeicherte Folieninhalt erneut gerendert. Ausstehende Render-Aufträge werden bei einer direkten Neuzeichnung oder beim Zerstören des Widgets abgebrochen, periodische Vorschau-/Startaufträge beim Programmende ebenfalls. Tests für die Uhr, nächste Liedfolie, Bild-Text-Overlay und verspätete Fensteranzeige prüfen weiterhin tatsächlich gerenderte Canvas-Elemente. Der Installer-Workflow bleibt ausschließlich manuell. Ein separater Windows-Testworkflow baut keinen Installer.

## Neu in 0.17.10
Auf dem Entwicklungsbranch feature/license-management, aufbauend auf 0.17.8 (ca8ba1087d2c69791210381e5903c709742064cd) und den danach hinzugekommenen 0.17.9-Änderungen. Kein Rückgriff auf den veralteten Main-Branch.

- macOS: Aqua-Tk-Reopen-Ereignis stellt ausschließlich das Hauptfenster wieder her und fokussiert es; Ausgabe-, Kamera- und Countdown-Funktionen werden nicht aufgerufen.
- macOS: gerundetes transparentes Icon aus dem vorhandenen Kupferlogo, PNG und ICNS aus demselben Master. Windows-Assets unverändert.
- Lied mit Bildregie: Bildschirmzuordnung über stabile Ausgabe-IDs, je Ablauf-Lied gespeichert; Bilder, Liedtext, Bild und Liedtext, Schwarz und Keine Ausgabe. Vorgaben: Beamer zeigt Bilder, Stage und weitere Ausgänge zunächst Liedtext. Keine Ausgabe öffnet kein Fenster; bereits geöffnete Ausgaben folgen der bestehenden Einstellung Schwarz/Beibehalten. Dauerhafte Uhren bleiben bei Schwarz sichtbar. Versweise Bildvererbung und Liedtext-/Schwarz-Reset für bildfähige Ausgaben bleiben erhalten. Bild und Liedtext nutzt gedimmtes Bild und weißen Text. Die gemeinsame nächste Liedfolie bleibt auf Textausgaben verfügbar. Änderungen an der Bildregie sind rückgängig zu machen, ohne die laufende Live-Ausgabe zu verändern.
- Vorschau: alle Bildschirmzuordnungen auf den Folienkacheln; rechts Hauptausgabe plus wählbarer weiterer Bildschirm, Live-Monitor aus tatsächlichen Ausgabeflächen.
- Native Abnahme: minimiertes Hauptfenster im Dock anklicken, während Beamer/Stage weiterlaufen; Finder-/Dock-Icon vor und nach Start vergleichen; mindestens drei Ausgaben mit unterschiedlichen Modi, Verswechsel vor/zurück, Bildvererbung, Schwarz und Keine Ausgabe, Speichern/Öffnen/Rückgängig. Physischer Mehrmonitor-/Dock-Test bleibt erforderlich.

## Neu in 0.15.3
Der Menüpunkt Aus SongBeamer (unverändert) entfällt. Automatisches Öffnen und ChurchTools ZIP / COL bleiben verfügbar. Die allgemeine Importkompatibilität bleibt unverändert. Menütest angepasst.

## Neu in 0.15.2
Der separate Import-Button entfällt. Ablauf öffnen ist ein Dropdown mit automatischer Dateierkennung, Import aus ChurchTools ZIP / COL (mit Überschriften) und SongBeamer unverändert. Die vorhandene Importlogik und Dateiformate bleiben erhalten; Dateidialoge sind passend beschriftet. Menütests ergänzt.

## Neu in 0.15.1
Ablaufplan: Lieder blau, Bilder grün und PowerPoint-/PDF-Präsentationen orange. Eigene Farben im hellen und dunklen Design, auch für eingebettete Unterpositionen. Die aktive Auswahl behält die Typfarbe und erhält eine türkisfarbene Umrandung. Das vorhandene gebündelte Worship-Studio-Logo wird unter macOS explizit als natives Dock-/App-Symbol gesetzt und im App-Bundle geprüft. Windows erhält eine konsistente AppUserModelID und explizite Verknüpfungssymbole. Das bestehende Logo-Motiv bleibt unverändert. Die tatsächliche Darstellung im Dock und der Taskleiste muss auf installierten Systemen geprüft werden. Violette Kombinationen, Überschriftenfarben und rote Liedfehler bleiben erhalten. Der Listen-/Kachel-Umschalter im mittleren Bereich entfällt; die Kacheln und die drei Kachelgrößen bleiben verfügbar. Tests ergänzt.

## Neu in 0.15
PowerPoint-Import unter Hinzufügen und im Kontextmenü: .pptx/.ppt werden lokal mit installiertem LibreOffice oder PowerPoint in statische Folien umgewandelt; PDF kann ohne Office importiert werden. Die Folien werden als PNG-Dateien im lokalen Programmdatenordner gespeichert und bleiben ohne Originaldatei verfügbar. Ein Ablaufpunkt enthält alle Folien, mit Kacheln, Vorschau, Live-Ausgabe und Weiter-Schaltung. Animationen, eingebettete Videos und Übergänge werden nicht wiedergegeben. Der Installer enthält den PDF-Renderer, nicht Office/LibreOffice. Plattformabhängige Office-Konvertierung muss an realen Office-Installationen geprüft werden.

## Neu in 0.14.7
Folienkacheln, Vorschau, Live-Monitor und Ausgabe verwenden dieselbe 16:9-Referenzfläche (960 × 540) und dieselbe Schrift- und Umbruchberechnung. Schrift, Abstände und Layout skalieren proportional, ohne eigene Kacheltext-Kürzung. Längere Texte werden am Referenzlayout passend verkleinert; Stage-spezifische Zusatzinformationen bleiben erhalten. Kombinations- und Rich-Text-Darstellungen nutzen ebenfalls die gemeinsame Berechnung. Abweichende Monitorformate erhalten schwarze bzw. dunkle Ränder. Kamerakacheln zeigen einen Platzhalter bzw. den letzten verfügbaren Frame; sie sind keine zusätzlichen laufenden Kamerastreams. Unicode-Normalisierung und Unterstützung älterer Zeichencodierungen sowie Delphi-Zeichencodes in .col-Dateien verbessern die Umlautdarstellung; die Folien-Schriftberechnung verwendet normalisierten Text. Tests ergänzt.

## Neu in 0.14.6
Der Button unten rechts heißt jetzt Ausblenden statt Schwarz. Die bisherige Schwarzschaltung bleibt unverändert.

## Neu in 0.14.5
Aktive Folien behalten die ursprüngliche Abschnittsfarbe im unteren Balken. Nur das Wort LIVE erhält einen kleinen roten Hintergrund mit weißer Schrift; rote Rahmen um Live-Folie und Live-Ansicht bleiben bestehen. Regressionstest prüft Balkenfarbe und separates LIVE-Feld.

## Neu in 0.14.4
Transparenzregler für Bild-in-Bild und Textoverlay rastet in 10-Prozent-Schritten ein. Bestehende Zwischenwerte werden auf die nächste 10er-Stufe gerundet (z. B. 65 auf 70). Aktive Live-Ansicht und Live-Folienkachel sind rot umrandet; LIVE-Beschriftung und Listenmarkierung ebenfalls rot. Vorschau und normale Auswahl behalten die bisherigen Farben. Bei Schwarz oder geschlossener Hauptausgabe verschwindet die Live-Markierung. Tests ergänzt.

## Neu in 0.14.3
Bild-in-Bild und Textoverlay: Transparenz des Texthintergrunds von 0 bis 100 Prozent je Kombination einstellbar. Layoutbeispiel, Vorschau und Live-Ausgabe berücksichtigen die Einstellung; Schrift bleibt deckend. Echte RGB-Alpha-Mischung des Kamerabilds bzw. Bildhintergrunds, nicht nur eine optische Annäherung. Split-Screen unverändert. Ältere Kombinationen bleiben standardmäßig deckend. Tests für Pixelwerte, Speicherung und Live-Zuordnung ergänzt; reale Kamera-Performance noch zu prüfen.

## Neu in 0.14.2
Kombinationsdialog verwendet die tatsächlichen Positionsnummern des Ablaufplans statt einer separaten Nummerierung der gefilterten Auswahl. Eingebettete Unterpositionen zeigen die Nummer des Containers mit Unterindex (z. B. 04.1 und 04.2); dieselben Nummern werden im Bearbeitungsdialog verwendet. Regressionstest ergänzt.

## Neu in 0.14.1
Kombinationen sind violette Container mit zwei eingerückten Originalpositionen; neue Gruppen stehen am Platz der früheren ersten Position. Unterpunkte werden als Bestandteile angezeigt und wählen beim Anklicken die Kombination aus. Beim Entfernen/Auflösen werden die Originale in ihrer Reihenfolge freigegeben, auch bei fehlenden Medien. Drag-and-drop verschiebt die Gruppe gemeinsam. Layoutdialog mit drei klickbaren schematischen Beispielbildern, dynamischer Vorschau von Größe und Spiegelung sowie Wechsel des Text-Unterpunkts. Eindeutige Alt-Kombinationen aus 0.14 werden beim Laden gruppiert, mehrdeutige Alt-Kopien bleiben aus Sicherheitsgründen erhalten. Tests ergänzt.

## Neu in 0.14
Kombinationspositionen per Rechtsklick: Live-Kamera oder Bild mit Lied, Bibel, Text oder Countdown kombinieren. Layouts Split-Screen, Bild-in-Bild, Textoverlay mit dunklem Textband; Größe 25–75 %, Spiegelung bzw. obere Textposition. Eigene gespeicherte Kopien der Inhalte, Originalpositionen bleiben erhalten. Ausgabezuordnung, Vorschau, Folienwechsel, Countdown und Kamera-Stream unabhängig von Folienwechsel; Layout bearbeiten und Kombination entfernen. Automatisierte Tests ergänzt, tatsächliche Kamerageräte und Mehrmonitor-Performance müssen praktisch geprüft werden.

## Neu in 0.13.3
Ausgabefenster werden bei Verlust oder Änderung des zugeordneten Displays automatisch geschlossen (Prüfung alle 500 ms). Keine automatische Umleitung oder Wiederöffnung. Escape schließt das einzelne Ausgabefenster, Strg+Umschalt+F12 (Mac auch Cmd+Umschalt+F12) schließt alle Ausgaben, ohne das Programm zu beenden. Kamera-Callbacks tolerieren geschlossene Fenster. Regressionstest simuliert das Abziehen eines Projektors; physischer Test noch offen.

## Neu in 0.13.2
Bibelstellen direkt unter den Folienkacheln bearbeiten. Buch, Kapitel, Übersetzung und bisheriger Versbereich sind vorausgewählt. Übernehmen ersetzt die Position ohne Live-Unterbrechung; Zurücksetzen verwirft den Entwurf. Mehrteilige Referenzen behalten die direkte Gesamteingabe. Tests für Referenz-Vorauswahl ergänzt.

## Neu in 0.13.1
Bibelstellen per Rechtsklick in eine andere lokal installierte Übersetzung wechseln. Referenzbereiche bleiben erhalten; fehlende Verse oder abweichender Versumfang verhindern den Wechsel. Ausgabezuordnung, Design und laufende Live-Ausgabe bleiben unverändert. Kompaktere Bibelversauswahl ohne Leerzeilen. Tests ergänzt.

## Neu in 0.13
Benutzerdefinierte Ausgabeprofile: anlegen, umbenennen, entfernen, physischen Bildschirm und Standardaktivierung zuordnen. Stabile interne IDs erhalten bestehende Ablaufzuordnungen und bisherige Beamer/Stage/Zusatz-Profile. Pro Position direkte Rechtsklick-Checkboxen bei bis zu vier Ausgaben, vollständiger scrollbarer Auswahldialog auch für mehr Ausgaben, Standard wiederherstellen. Rote umrandete Hinweise bei eingeschränkter Auswahl (auch keine Ausgabe), variable Zeilenhöhen mit Drag-and-drop. Live-Ausgabe ändert sich erst beim nächsten Senden; nicht gewählte Ausgaben folgen Schwarz/Beibehalten. Live-Monitor zeigt weiterhin die Beamer-Ausgabe bzw. erste Ausgabe ohne Beamer-Profil. Entfernte IDs werden nicht umgeleitet. Mac-Build-Korrektur: native UUID-Abfrage statt in PyObjC 11.1 nicht exportierter Quartz-Funktion; Fallback auf System-Display-ID. Tests ergänzt; reale Geräte, Darstellung und neue Builds müssen bestätigt werden.

## Neu in 0.12
Zentrale Einstellungen statt Einrichten-Menü. Bildschirm-/Beamerauswahl über native Windows-Monitor-API bzw. macOS NSScreen; Name, Auflösung und Desktopposition, Aktualisieren, getrennte persistente Zuordnung für Beamer/Stage/Zusatz, manuelle Fensterposition als Alternative. Automatisches randloses Anzeigen auf zugeordnetem Display bei nächster Ausgabe; bei nicht verbundenem Ziel keine neue Live-Ausgabe auf einem anderen Bildschirm. Schutz vor doppelter Zuordnung und Warnung bei Hauptbildschirm. Kachelgrößen Klein (140), Mittel (200), Groß (300) als exklusiv auswählbare Checkboxen; Auswahl lokal gespeichert. Tests ergänzt. Hardware, DPI, Anordnung mehrerer Monitore und tatsächliche Darstellung müssen auf Zielsystemen geprüft werden.

## Neu in 0.11.3
Beim Öffnen eines Ablaufs werden nicht aufgelöste Lieder vor dem Fehlerdialog im verknüpften Liederordner gesucht (Index wird zuvor aktualisiert). Eindeutiger relativer Pfad, Dateiname oder exakter Titel/Dateistamm, einschließlich bekannter Standard-Arrangement-Endung; keine unscharfe Zuordnung, mehrdeutige Treffer bleiben Fehler. Bei nicht erreichbarem Ordner steht der letzte Index zur Verfügung. Bereits vorhandene Lieder bleiben unverändert. Rechtsklick bietet erneute Ordnersuche. Untere Ablauf-Schaltflächen entfernt; Neuer Ablauf neben Ablauf öffnen im oberen Kopfbereich. Überschrift hinzufügen über Hauptmenü oder Kontextmenü, Löschen/Rückgängig im Kontextmenü; Tastatur-Undo bleibt erhalten. Regressionstest ergänzt; Plattform-Build und visuelle Bedienung noch zu bestätigen.

## Neu in 0.11.2
Drag-and-drop im Ablaufplan: einzelne Positionen per Maus verschieben, Überschriften zusammen mit ihren Gruppen an gültige Gruppengrenzen ziehen. Einfügelinie, Drag-Griff, automatisches Scrollen am Rand, Escape oder Loslassen außerhalb der Liste bricht ab. Reihenfolge wird erst beim Ablegen gespeichert; Rückgängig bleibt verfügbar und Live-Zeilen behalten ihre Identität. Pfeile bleiben als alternative Bedienung erhalten. Regressionstest für Reihenfolge und Gruppengrenzen; tatsächliche Mausbedienung auf den Zielsystemen noch zu prüfen.

## Neu in 0.11.1
Lokalen Liederordner dauerhaft in der Liedbibliothek verknüpfen, beim Start und beim Öffnen der Bibliothek automatisch rekursiv nach SNG-Dateien durchsuchen; manuell aktualisieren oder Verknüpfung lösen. Getrennter SQLite-Index, bei nicht erreichbarem Ordner bleibt der letzte erfolgreiche Index verfügbar. Interne Lieder haben bei gleichem Titel Vorrang; Ordnerdateien bleiben unverändert, Bearbeitungen werden intern gespeichert. Intel-Mac-Kamerabibliothek: PyObjC 11.1 statt 13.1 wegen fehlender Swift-CoreMedia-Bibliothek unter macOS 15 Intel; neuer Build muss Korrektur bestätigen.

## Neu in 0.11
Mehrzeiliger Texteditor mit optionalem Ablauftitel, Fett, Kursiv, Durchgestrichen und Schriftgröße pro markiertem Textbereich (ohne Markierung ganzer Text). Formatierung wird im Ablauf gespeichert und auf Kacheln, Vorschau und Ausgaben dargestellt. Lange Texte auf mehrere Programmpunkte verteilen. Rechtsklick zum erneuten Bearbeiten. Live-Kamera: native Geräteliste über DirectShow unter Windows und AVFoundation unter macOS, Aktualisierung ohne Kameraaufnahme, Auswahl nach Gerätenamen, erneute Geräteauflösung vor Ausgabe, RTSP optional. Kamera wird erst bei Live-Ausgabe geöffnet. OS-Berechtigungen und Belegung durch OBS können Nutzung verhindern. Plattformtests mit realer Hardware stehen aus.

## Neu in 0.10.2
Versnummern werden direkt vor dem Bibeltext auf jeder Präsentationsfolie angezeigt, einschließlich Kacheln, Vorschau, Beamer, Stage und Zusatzausgabe. Bestehende Bibelübersetzungen und gespeicherte Referenzen werden unverändert weiterverwendet; keine Datenmigration oder erneuter XML-Import nötig. Regressionstests für Einzelvers, Versbereich, Kapitel und explizite Übersetzung ergänzt.

## Neu in 0.10.1
Bibel-XML-Import für Zefania und nummerierte book/chapter/verse-Dateien. Übersetzungsname wird aus Metadaten vorgeschlagen; Rechtehinweise werden lokal erhalten. Import vollständig in bestehender library.sqlite gespeichert, Standardübersetzung sofort in settings.json gesichert; beim Start wird eine installierte Übersetzung gewählt, falls die vorherige fehlt. Ersetzen nur mit Bestätigung und transaktionalem Rollback. Lokaler Test mit der bereitgestellten Schlachter-2000-Datei: 66 Bücher, 1189 XML-Kapitel (davon 1 leer), 31150 Verse, erneutes Öffnen der Datenbank und Versabfrage erfolgreich. Originaldatei und Bibeltexte werden nicht ins Repository übernommen. Synthetische Regressionstests ergänzt. Installer-Build noch zu bestätigen.

## Neu in 0.10
Einheitliches Dialogdesign mit Studio-Kopf, Hell-/Dunkel-Farben, Eingabefeldern und Aktionsleiste. Überarbeitet: Liededitor und Liedbibliothek, Medienbibliothek, Bibelmodule, Überschriften, Abschnittsfarben, Ausgabe- und Designeinstellungen, Ablaufprüfung, fehlende Lieddateien, Infofenster und Eingabedialoge. Bibelauswahl mit allen 66 Büchern des bisherigen Datenmodells, Buchsuche, Übersetzung, Kapitel-Dropdown und scrollbar lesbaren Versen; zusammenhängende Bereiche per Mausziehen oder Umschalt+Pfeiltasten markieren. Auswahl speichert die Übersetzung explizit, direkte Referenzeingabe bleibt möglich. Nur lokal importierte Bibeltexte sind verfügbar; fehlende Verse werden nicht erfunden. Native Datei-/Farbwähler und Sicherheitsmeldungen bleiben systemabhängig. Tests ergänzt; reale Darstellung und Installationspakete noch zu prüfen.

## Neu in 0.9.3
Build-Fix: verbliebenen doppelten, syntaktisch ungültigen Quellcode am Ende des Importers entfernt. Die Node.js-24-Umstellung ist in allen drei Build-Jobs bereits bestätigt. Syntaxprüfung und sämtliche Funktionstests bleiben verpflichtend. Keine Änderung der Nutzerdaten.

## Neu in 0.9.2
Build-Korrektur: abgeschnittenen regulären Ausdruck und fehlende Funktionsdefinitionen im ChurchTools-Importer wiederhergestellt. GitHub Actions auf Node.js-24-kompatible Versionen (checkout v6, setup-python v6, upload-artifact v6) aktualisiert; explizite Syntaxprüfung vor den unveränderten Funktionstests. Keine Änderungen an Benutzerdaten oder Bedienfunktionen. Erfolgreicher Plattform-Build noch zu bestätigen.

## Neu in 0.9.1
Sicherheitsabfrage beim Beenden des Hauptprogramms, auch über die üblichen Tastenkürzel. Abbrechen ist voreingestellt; laufende Ausgabe, Kamera und Timer bleiben dabei unverändert. Erst nach Bestätigung werden Ablauf und Einstellungen gespeichert und die Anwendung geschlossen. Bei Speicherfehler bleibt sie geöffnet. Erzwungenes Beenden durch das Betriebssystem kann nicht verhindert werden. Tests ergänzt; Plattform-Build noch zu prüfen.

## Neu in 0.9
Fehlende oder ungültige SNG-Dateien bleiben Liedpositionen, rot markiert, mit Fehlerdialog beim Import und direkter Zuordnung per Rechtsklick. Song-Erkennung: SNG-Dateiendung, Arrangement-Titel oder bei ChurchTools fehlender Dateiname plus blauer Farbmarker aus dem bekannten Export. Nicht eindeutig gekennzeichnete Lieder können nicht sicher von sonstigen Positionen unterschieden werden. Keine stille Ersetzung aus der Bibliothek. Ablaufgruppen: Jede Überschrift umfasst die folgenden Einträge bis zur nächsten Überschrift; alle Kindpositionen eingerückt, neue Inhalte bei Auswahl einer Überschrift am Gruppenende, bei Auswahl eines Kindes dahinter. Verschieben einer Überschrift bewegt die Gruppe als Ganzes. Kontextmenü mit eigener hell/dunkel angepasster Gestaltung, Tastaturbedienung und Einfügeaktionen. Originaldateien, bestehende Daten und Branding bleiben unverändert. Tests ergänzt; Plattform-Build und visuelle Bedienung noch zu prüfen.

## Neu in 0.8
ChurchTools-Ablauf: Bei Schedule.col (auch in ZIP) werden alle Positionen außer Liedern und Bibelstellen zu farbigen, nicht projizierten Überschriften. Exakt gleiche Überschriften (Groß-/Kleinschreibung und Leerraum ignoriert) werden innerhalb eines zusammenhängenden Blocks von Überschriften zusammengefasst; Lieder und Bibelstellen bilden Blockgrenzen und bleiben vollständig erhalten, auch bei fehlender Lieddatei. Ursprüngliche Eigenschaften zusammengefasster Einträge bleiben in merged_properties erhalten. Menüpunkte Import > ChurchTools und SongBeamer unverändert erlauben die explizite Wahl des Importmodus. JSON-Pläne bleiben unverändert. Bestehende Pläne werden nicht automatisch umgeschrieben.

Kupferfarbenes Nutzerlogo: eine prüfsummengeschützte 320px WebP-Ableitung des bereitgestellten Originals liegt in assets/logo.webp.b64. Build erzeugt PNG-Logo, Bildmarke, Windows-ICO, macOS-ICNS und Installationsgrafiken. Windows Setup, Programm-EXE, Verknüpfungen, App-Fenster und Über-Dialog sowie macOS-App erhalten die Bildmarke bzw. das Logo. Die Bildmarke ist für kleine Icons aus dem Original ausgeschnitten; keine neue Gestaltung. Benutzer können das Oberflächenlogo ausdrücklich ändern oder zurücksetzen. Bestehende lokale Logodateien werden nicht gelöscht; das neue Standardlogo hat bis zur nächsten ausdrücklichen Auswahl Vorrang. Das Logo wird nicht ungefragt auf Gottesdienstfolien eingeblendet. Build und tatsächliche Betriebssystemdarstellung noch zu prüfen.

## Neu in 0.7
Liededitor per Rechtsklick im Ablauf, auf Folienkacheln und in der Liedbibliothek (auch per Bearbeiten-Schaltfläche). Einzelne Abschnitte, Metadaten und wiederholbare Abspielreihenfolge bearbeiten. Ablaufänderungen optional in der Bibliothek speichern; Originaldateien bleiben unverändert. Farbige Überschriften vor einem Programmpunkt einfügen, Text und Farben bearbeiten; standardmäßig nur Ablaufgliederung, optional projizierbare Folie mit Schriftgröße. Abschnittsbalken mit frei einstellbaren Farben für Vers, Refrain, Bridge, Pre-Chorus, Intro, Outro und Sonstige. Farben werden lokal gespeichert, ohne die Live-Ausgabe zu ändern. Tests ergänzt; Builds und Bedienung auf realen Systemen noch zu prüfen.

## Neu in 0.6
Eigenständige helle Oberfläche mit Weiß, kühlem Grau und Petrol; optionaler dunkler Graphitmodus (Umschalten beim nächsten Start); größere Typografie, abgerundete Folienkacheln und Hauptaktionen, zweizeilige Ablaufpositionen, verschiebbare Trennleisten, kompakte Navigation und eine gemeinsame Live-Steuerungsleiste. Neue Präsentationsvorlagen Studio, Küstenlicht und Sandstein; alte Vorlagen und Benutzerdaten bleiben erhalten. Tests und Builds müssen erfolgreich abgeschlossen werden; keine Freigabe für produktive Gottesdienste.

## Neu in 0.5
Eigener Studio-Arbeitsbereich: kompakte Werkzeugleiste, Ablauf links, zentraler Folienbrowser (Kacheln oder Liste, skalierbare Vorschau, Abschnittsfarben, Live-Markierung), rechts Live-Beamer und separate Vorschau. Einzelklick bereitet vor; Doppelklick sendet live. Lokale Bildbibliothek mit Suche, Vorschaubildern und Mehrfachimport. Inspiration: offizielle ProPresenter-Dokumentation (Bedienkonzepte, keine fremden Grafiken oder fremder Quellcode). Noch kein Video-/Audio-Browser oder umfassender Designeditor. Windows- und Mac-Builds müssen getestet werden.

## Neu in 0.4
Eigenständige dunkel-violette Oberfläche mit Seitenleiste; echte getrennte Vorschau/Live-Ansicht (Beamer); skalierende Textdarstellung mit separater Überschrift; sieben Designvorlagen; zusätzlicher Stage-Hinweis auf nächsten Liedabschnitt; lokale Bilder; Countdown; Ablaufprüfung; neuer Ablauf und Rückgängig für letzte Entfernung; Volltextsuche in Liedbibliothek; keine automatische Überschreibung vorhandener importierter Lieder; Kameraerfassung im Hintergrund; eigenes Logo als PNG/JPG über die Oberfläche. Das im Chat gezeigte Originalbild liegt noch nicht als nutzbare Datei vor, daher nicht fest in den Installer eingebettet. Bestehende Benutzerdaten und AppId bleiben unverändert.

## Aktueller Umfang
ZIP/COL/SNG-Import; Erkennung von Bibel:-Positionen; lokale SQLite-Liedbibliothek; Einfüge-Erkennung strukturierter Texte und Metadaten mit Formular; importierbare Zefania-XML-Übersetzungen; Versbereiche und mehrere Referenzen; drei getrennte Ausgabefenster mit Zuordnung pro Position; Überschriften global je Ausgabe bzw. pro Position; zehn Designs und einfacher Farb-/Schrifteditor; Kamera über OpenCV (USB/RTSP, hardwareabhängig); automatische Speicherung; OBS bleibt eigenständig.

## Grenzen
Nicht für den Gottesdienst freigegeben. Keine vollständige SongBeamer-Parität. Keine mitgelieferten Bibeltexte, keine vollständige Akkord-/Mehrsprachigkeitserkennung, kein umfassender Designeditor, keine PowerPoint-, PDF-, Audio-, NDI-, MIDI-, OSC-, Makro- oder vollständige Medienengine, kein Kamera-Hintergrund/automatischer Wiederverbindungsmechanismus, keine automatische physische Monitorauswahl. Bilder werden lokal kopiert; JSON-Pläne mit Bildern sind noch nicht vollständig portabel. Ausgabefenster manuell auf Monitore ziehen, F11 für Vollbild. Kamera/OBS, echte ChurchTools-Bibelpositionen, Installation und Mehrmonitorbetrieb müssen praktisch geprüft werden. Keine Signierung oder Notarisierung. Bibliotheks- und Inhaltslizenzen vor kommerzieller Veröffentlichung überprüfen.

## Installation
GitHub Actions erzeugt nach erfolgreichem Build ein privates Windows-Setup-Artefakt mit Python/Tk und Bibliotheken. Für Testpakete im Repository angemeldet unter Actions den erfolgreichen Lauf auswählen. ZIP des Build-Artefakts öffnen und Setup-EXE ausführen. macOS-Builds werden ebenfalls automatisch für Apple Silicon (arm64) und Intel (x86_64) ausgelöst. Die DMG-Dateien enthalten die Anwendung samt Python und Bibliotheken. Im Finder unter „Über diesen Mac“ steht der Prozessortyp. DMG öffnen und Worship Studio in Programme ziehen. Die Testversion ist nur ad-hoc signiert, nicht mit Apple Developer ID signiert oder notarisiert; Gatekeeper kann den Start blockieren. Getestete Mindestversion von macOS noch offen. GitHub-Private-Artefakte sind nach Build-Erfolg 30 Tage verfügbar. Nutzerdaten liegen in ~/.worship-studio; Updates sollen diese nicht löschen. Kein separater Python-Download erforderlich.

## Entwicklungsziel
Windows/macOS, einfache Bedienung, Offline-Kern, kommerzieller Vertrieb möglich, vollständiger Funktionsumfang von SongBeamer als Ziel. Bestehende Daten erhalten. Alle bislang vereinbarten Funktionen bleiben verbindliche Anforderungen; keine Streaming-Regie. Tests und Rechteprüfung vor Freigabe.
