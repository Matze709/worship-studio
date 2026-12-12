# Worship Studio 0.3 – interne Testversion

Privater, eigenständiger Quellcode. Keine Originalprogramme, Lied- oder Bibeltexte im Repository.

## Aktueller Umfang
ZIP/COL/SNG-Import; Erkennung von Bibel:-Positionen; lokale SQLite-Liedbibliothek; Einfüge-Erkennung strukturierter Texte und Metadaten mit Formular; importierbare Zefania-XML-Übersetzungen; Versbereiche und mehrere Referenzen; drei getrennte Ausgabefenster mit Zuordnung pro Position; Überschriften global je Ausgabe bzw. pro Position; vier Designs und einfacher Farb-/Schrifteditor; Kamera über OpenCV (USB/RTSP, hardwareabhängig); automatische Speicherung; OBS bleibt eigenständig.

## Grenzen
Nicht für den Gottesdienst freigegeben. Keine vollständige SongBeamer-Parität. Keine mitgelieferten Bibeltexte, keine vollständige Akkord-/Mehrsprachigkeitserkennung, kein umfassender Designeditor, keine PowerPoint-, PDF-, Audio-, NDI-, MIDI-, OSC-, Makro- oder Medienengine, kein Kamera-Hintergrund/automatischer Wiederverbindungsmechanismus, keine automatische physische Monitorauswahl. Ausgabefenster manuell auf Monitore ziehen, F11 für Vollbild. Kamera/OBS, echte ChurchTools-Bibelpositionen, Installation und Mehrmonitorbetrieb müssen praktisch geprüft werden. Keine Signierung oder Notarisierung. Bibliotheks- und Inhaltslizenzen vor kommerzieller Veröffentlichung überprüfen.

## Installation
GitHub Actions erzeugt nach erfolgreichem Build ein privates Windows-Setup-Artefakt mit Python/Tk und Bibliotheken. Für Testpakete im Repository angemeldet unter Actions den erfolgreichen Lauf auswählen. ZIP des Build-Artefakts öffnen und Setup-EXE ausführen. macOS-Build ist optional manuell auslösbar. Nutzerdaten liegen in ~/.worship-studio; Updates sollen diese nicht löschen. Kein separater Python-Download erforderlich.

## Entwicklungsziel
Windows/macOS, einfache Bedienung, Offline-Kern, kommerzieller Vertrieb möglich, vollständiger Funktionsumfang von SongBeamer als Ziel. Bestehende Daten erhalten. Alle bislang vereinbarten Funktionen bleiben verbindliche Anforderungen; keine Streaming-Regie. Tests und Rechteprüfung vor Freigabe.
