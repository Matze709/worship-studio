# Worship Studio 0.7 – interne Testversion

Privater, eigenständiger Quellcode. Keine Originalprogramme, Lied- oder Bibeltexte im Repository.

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
