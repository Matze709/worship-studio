## Version 0.17.44 (macOS arm64 / Windows x64 Preview) – Build beauftragt

- Schriftgrößenbereiche für Bibel- und Liedtexte, vollständige SNG-Metadaten einschließlich Copyright und Kategorien, CT-Standardübersetzung mit Vorrang ausdrücklich genannter Übersetzungen, verbesserte Bibel-Live-Erkennung, CT-Medienimport und Ein-Klick-Liveschaltung mit Bildschirmhinweis. Native Funktionsprüfung mit echten Monitoren, Mikrofon und CT-Verbindung bleibt ausstehend.
- Vorabregression: 469 Tests, 428 bestanden, 41 umgebungsbedingt übersprungen. GitHub Actions führt auf beiden Plattformen Tests, Paketbau und Upload-Prüfung aus. Der Release-Entwurf wird erst nach beiden erfolgreichen Uploads veröffentlicht.

## Unveröffentlicht – Liedschriftgrößenbereich und vollständige SNG-Informationen

- Einstellungen → Lieder → Schrift: minimale und maximale Liedtextgröße (12–120 px) pro Ausgabe bzw. Lied; die bisherige Größe bleibt Maximum, der Standard für das Minimum ist 24 px (höchstens das Maximum). Die Vorschauzeile hat unverändert eine eigene Schriftgröße. Einstellungen bleiben dauerhaft gespeichert, bestehende Folienreihenfolge und Bildregie unverändert. Bei außergewöhnlich langen Folien darf die Mindestgröße zur Vermeidung von Textverlust unterschritten werden; die Vorschau und Ablaufprüfung weisen darauf hin. Bei extremen Layouts, die auch bei kleinster Schrift nicht passen, bleibt die bestehende Aufforderung zum Aufteilen. Bei deaktivierter automatischer Verkleinerung gilt die Maximalgröße fest.
- SNG-Liededitor: SongBeamer-Copyright `#(c)` (auch wenn das alte Copyright-Feld leer ist), CCLI-Aliasse und Musik-Angaben aus vorhandenen Feldern anzeigen; Kategorien bearbeiten. Weitere SNG-Informationen zeigen sämtliche Original-Metadaten an, einschließlich technischer Kennungen, Sprachanzahl, Editor, Version und Reihenfolge. Änderungen an bekannten Feldern aktualisieren vorhandene SNG-Schlüssel; unbekannte Felder und Originalschlüssel bleiben beim lokalen Speichern und Export erhalten. Keine fehlenden Angaben erraten.
- Regression: 469 Tests, 428 bestanden, 41 umgebungsbedingt übersprungen; sieben zusätzliche Tests für Größen, Geltungsbereiche, Überlauf, Ablaufprüfung sowie Metadaten/Export. Echte ChurchTools-Verbindung, native macOS-/Windows-GUI und physische Ausgaben nicht separat geprüft. Kein neuer Installer.

## Unveröffentlicht – Minimale und maximale Schriftgröße für Bibeltexte

- Einstellungen → Bibliothek → Bibel-Darstellung: zwei Pixelgrößen (12–120 px) mit Auswahlfeld und Beispielvorschau, unabhängig von Liedern und sonstigem Präsentationsdesign. Standard 24–40 px auf 960 × 540; eine bisher kleinere Designgröße wird beim ersten Öffnen berücksichtigt. Gleiche Grenzen bedeuten feste Schriftgröße. Die Werte werden dauerhaft gespeichert und proportional auf die Ausgabegröße skaliert.
- Bibelverse werden nicht über die Maximalgröße vergrößert oder unter die Mindestgröße verkleinert. Passt ein Vers bei Mindestgröße nicht auf eine Folie, werden die Textzeilen mit derselben Bibelstellenüberschrift auf mehrere Folien verteilt. Auch Bild-/Bibel-Kombinationen verwenden dieselbe Logik relativ zum Textbereich. Falls selbst eine Textzeile nicht in ein extremes Layout passt, erscheint beim Vorbereiten ein verständlicher Fehler statt abgeschnittenen Textes. Bereits live gesendete Inhalte bleiben beim Speichern unverändert.
- Regression: 462 Tests, 421 bestanden, 41 umgebungsbedingt übersprungen; fünf neue gezielte Tests mit simulierten Schriftmetriken für kurze/lange Verse, feste Größen, volle und kombinierte Layouts, vollständige Texte, Einstellungen und unveränderte Live-Payloads. Native GUI und tatsächliche Schriftmetriken auf macOS/Windows nicht separat geprüft. Kein neuer Installer.

## Unveröffentlicht – Eigene Standardübersetzung für ChurchTools-Importe

- Einstellungen → ChurchTools: Standardübersetzung aus installierten Bibelmodulen wählen und unabhängig von der Verbindung dauerhaft speichern. Ohne CT-Vorgabe (oder nach Entfernung des Moduls) wird die vorhandene allgemeine Standardbibel als Auswahl vorgegeben. Umbenannte Module werden über ihre Versionsaliasse aufgelöst.
- ChurchTools-Import: Dropdown mit der gespeicherten CT-Vorgabe; eine abweichende Auswahl gilt nur für den aktuellen Import. Die Übersetzung wird ausschließlich an Referenzen ohne explizite Übersetzung angehängt und im importierten Ablauf fest gespeichert. Angaben mit „Aus …“, in Klammern und bekannte Inline-Bezeichnungen behalten Vorrang; fehlende ausdrücklich genannte Module werden nicht durch die Standardbibel ersetzt.
- Die Schreibweise „Römerbrief“ wird unterstützt. Alle sieben Referenzen aus dem gemeldeten Ablauf wurden in einem simulierten Datensatz der Predigt-Dienstgruppe übernommen; Zugriff auf die echte CT-Dienstgruppe wurde nicht geprüft.
- Regression: 457 Tests, 416 bestanden, 41 umgebungsbedingt übersprungen (einschließlich nativer GUI-Darstellung). Auswahl, Persistenz, Umbenennen/Löschen, Übersetzungsvorrang und lokale Versauflösung geprüft. Kein neuer Installer.

## Unveröffentlicht – Bibel-Live-Erkennung: zusammenhängende Referenzen und Sprachvarianten

- Gesprochene Bibelstellen werden auch bei typischen Whisper-Varianten erkannt: getrennte Buchnamen, ähnlich geschriebene Namen, Punkt statt Komma zwischen Ziffern, „im dritten Kapitel“, „im Vers“, „Vers Nummer“ und nummerierte Briefe mit leicht abweichender Schreibweise. Unklare nummerierte Briefe werden weiterhin nicht geraten.
- Der lokale Erkennungsdienst hält einen kurzen, begrenzten Referenzkontext über aufeinanderfolgende Audioblöcke (max. 6 Sekunden zwischen Blöcken, max. 240 Zeichen) und verbindet passende Buch-, Kapitel-, Vers- und Bereichsfragmente. Unabhängige neue Referenzen haben Vorrang; bei Stille oder größerer Unterbrechung wird der Kontext verworfen.
- Erkannte, in der ausgewählten Übersetzung nicht verfügbare Referenzen erscheinen im Verlauf als „nicht verfügbar“, ohne einen gültigen ausgewählten Vorschlag zu verdrängen. Keine automatische Liveschaltung.
- Regression: 454 Tests, 413 bestanden, 41 umgebungsbedingt übersprungen; 24 gezielte Sprachtests, davon 23 bestanden und 1 nativer GUI-Test übersprungen. Simulierte Whisper-Ausgaben über mehrere Audioblöcke geprüft. Physisches Mikrofon, echtes Whisper-Modell und native macOS-/Windows-GUI nicht geprüft. Kein neuer Installer.

## Unveröffentlicht – Roter Bildschirmhinweis im Livebild

- Roter Warnstreifen mit weißer Schrift quer am oberen Rand der internen Live-Ansicht: „Kein externer Bildschirm verbunden“. Sichtbar schon vor der ersten Liveschaltung, unabhängig vom ausgewählten Inhalt, ohne die Folie selbst zu verändern. Auch fehlende einzelne zugeordnete Ausgaben und nach Wiederanschluss noch nicht live gesendete Ausgaben werden unterschieden. Hinweis wird automatisch aktualisiert und bei wieder verfügbarer Ausgabe entfernt; eine erneute Liveschaltung bleibt bewusst erforderlich, falls bislang nur intern gesendet wurde.
- Warnstreifen ist ein ausschließlich im Bedienfenster platzierter Label-Overlay, nie Bestandteil von Beamer, Stagemonitor, PowerPoint oder Export. Regression: 451 Tests, 410 bestanden, 41 umgebungsbedingt übersprungen; Topologie-, Warntext- und Ein-/Ausblendlogik geprüft. Physische Monitore und native GUI nicht separat getestet. Kein neuer Installer.

## Unveröffentlicht – Ein-Klick-Liveschaltung ohne angeschlossenen Beamer

- Fehlende zugeordnete Bildschirme blockieren das Liveschalten normaler Folien nicht länger. Die interne Live-Anzeige zeigt den tatsächlichen Folieninhalt mit rotem Rahmen und die Kachel erhält den vorhandenen roten LIVE-Rahmen samt Badge. Angeschlossene Ausgaben funktionieren weiterhin; nicht verbundene Ausgaben öffnen kein Ersatzfenster auf dem Bedienbildschirm und werden als „Nur intern“ gekennzeichnet. Bei weiterhin manuell benutzten Ausgabefenstern bleibt die manuelle Zuordnung erhalten. Native PowerPoint-Wiedergabe bleibt an verfügbare Ausgabefenster gebunden.
- „VORBEREITEN“ statt „VORSCHAU“ in der rechten oberen Anzeige; türkis markiert eine nur vorbereitete Kachel. Umschalt + Klick bereitet vor, auch bei aktivierter Ein-Klick-Liveschaltung. Die rote Markierung folgt ausschließlich der erfolgreich übernommenen Live-Folie, nicht der bloßen Auswahl.
- Regression: 449 Tests, 408 bestanden, 41 umgebungsbedingt übersprungen. Simulierte fehlende/teilweise verbundene Bildschirme, Ein-Klick-Aktion, Vorbereitung, Weiterklicken, schwarze Ausgabe, roter Live-Rahmen und Wechsel der Kachelmarkierung geprüft. Physische Bildschirme und native GUI nicht separat getestet. Kein neuer Installer.

## Unveröffentlicht – ChurchTools-Import für alle unterstützten Medien

- Event-Anhänge verwenden nun die zentrale Formatliste der Medienbibliothek: MP3/WAV/M4A/AAC/OGG/FLAC, MP4/MOV/WEBM/MKV/AVI/M4V, PNG/JPG/JPEG/BMP/WEBP/GIF, PPT/PPTX/PDF und direkt angehängte SNG-Dateien. Die Audio-/Videodateien werden als Originale dauerhaft mit korrektem Titel in der lokalen Medienbibliothek und als Audio-/Video-Position im Ablauf gespeichert. Der PowerPoint-Modus und der Download ausschließlich nach Bestätigung bleiben unverändert.
- Groß-/Kleinschreibung und beide CT-Dateinamenfelder werden berücksichtigt. Abgewählte Dateien werden ohne Fehlermeldung übersprungen; Dateitypen außerhalb der unterstützten Liste, externe Links, beschädigte Downloads und ungültige Lieder werden nicht ungeprüft übernommen. Audio-/Videoeinzeldateien bis 200 MiB, Gesamtdownloadbudget 500 MiB; SNG-Limit 4 MiB und bisheriges Bild-/Präsentationslimit 50 MiB bleiben bestehen.
- Regression: 444 Tests, 403 bestanden, 41 umgebungsbedingt übersprungen. Test der Sammelbestätigung mit MP3/WAV/Video, aller erlaubten Endungen, persistenter lokaler Dateien, Auswahlausschluss und portabler ZIP-Abläufe. Zusätzlich stille MP3- und schwarze MP4-Testdatei importiert und mit ffprobe geprüft. Echter ChurchTools-Server, native Wiedergabe und Installer nicht geprüft; kein neuer Release.

## Unveröffentlicht – Bibel-Live-Erkennung im mittleren Arbeitsbereich

- Mittleres Feld mit zwei Reitern „Präsentation“ und „Bibel-Live-Erkennung“ im bestehenden Farbschema. Ablauf links und Vorschau/Livebild rechts bleiben sichtbar. Menü, Einstellungen und Bibelpositions-Editor öffnen denselben eingebetteten Assistenten statt eines separaten Fensters.
- Start/Stopp, Mikrofonpegel, Status, Transkript, Vorschlagsverlauf, manuelle Referenzkorrektur, Übersetzung und Bibeltextvorschau im Reiter; Audioquelle, Eingangskanal und Modellverwaltung ausklappbar. Beim Wechsel zur Präsentation hört dieselbe Sitzung weiter, der Reiter zeigt den aktiven Zustand. Schließen stoppt und räumt die Sitzung auf; eine konkurrierende Lied-Erkennung wird verhindert.
- Erkennung allein ändert weder Ablauf noch Live-Ausgabe. „Zum Ablauf“, bestätigtes „Live senden“ und gezieltes Ersetzen einer ausgewählten Bibelposition wechseln nach der Aktion zur Präsentation. Bestehende Modelle und Audioeingangs-Einstellungen bleiben erhalten; die separate Bestätigung des ersten Modell-Downloads und der Live-Übernahme bleibt bestehen.
- Regression: 441 Tests, 400 bestanden, 41 umgebungsbedingt übersprungen; 32 gezielte Bibel-/Arbeitsbereich-/Tastenkürzeltests, 31 bestanden, 1 nativer GUI-Test übersprungen. Simulierte Aufnahme, Reiterwechsel, Vorschläge, explizite Übernahme, Abbruch, Schließen und gegenseitige Sperre der Assistenten geprüft. Native Darstellung und physisches Mikrofon unter macOS/Windows nicht geprüft. Kein neuer Installer.

## Unveröffentlicht – Vereinfachtes Bildschirmlayout für die Uhr

- Uhrzeit überall ausschließlich im Format HH:MM; die frühere Sekunden-Einstellung entfällt und wird bei alten Profilen ignoriert. Countdown-Medien bleiben unverändert.
- Keine Horizontal-/Vertikal-Regler mehr: Die Uhr erhält ausschließlich im Bildschirmlayout einen türkisen, gestrichelten Auswahlrahmen und lässt sich mit der Maus direkt am Text oder Rahmen greifen. Kein Positionssprung beim Anklicken; Begrenzung auf die sichtbare Ausgabefläche. Der Rahmen erscheint weder auf Beamer/Stagemonitor noch in den anderen Vorschauen.
- Schriftgröße als editierbares Dropdown mit üblichen Größen von 12 bis 180 px (960 × 540-Referenz). Individuelle bisherige Werte bleiben erhalten, eigene ganzzahlige Werte sind möglich. Ungültige Eingaben werden erklärt und nicht gespeichert. Uhrposition, Farbe, Hintergrund und Einstellungen pro Ausgabe bleiben erhalten.
- Regression: 437 Tests, 396 bestanden, 41 umgebungsbedingt übersprungen; 16 gezielte Layouttests, davon 13 bestanden und 3 native GUI-Tests übersprungen. Renderer, Altdaten, Rahmentrennung, Drag-Koordinaten, Dropdown und simulierte Dialogaktionen geprüft. Native Darstellung auf macOS/Windows nicht geprüft. Kein neuer Installer.

## Unveröffentlicht – Übersichtliche Lied-Einstellungen mit echten Pixelgrößen

- Dialog in vier kurze Bereiche gegliedert: Schrift (häufige Einstellungen), Titel (Liedtitel sowie Vers-/Refrainüberschriften pro Ausgabe), Nächste Folie (Vorschautext, Position, Hintergrund), Erweitert (Abstände, Effekte, Copyright/CCLI und Ablaufprüfung). Doppelte Vorschautextfarbe entfernt; Farbfelder mit sichtbarer Farbvorschau. Abhängige Optionen werden ausgegraut, wenn sie nicht wirken.
- Alle Schriftgrößen zeigen tatsächliche Pixelwerte auf der bestehenden 960 × 540-Referenzfläche, z. B. Liedtext 48 px bei unverändertem Design, Überschrift 16 px, nächste Zeile 20 px, Angaben 14 px. Abweichende gespeicherte Design- und Ausgabewerte werden korrekt angezeigt; je Größenfeld Standard-Schaltfläche und sichtbarer übergeordneter Wert. Die bisherige Design-Fallback-Funktion ist bei eigenem übergeordneten Schriftwert über „Designgröße (… px)“ weiterhin erreichbar; 0 wird nie als sichtbare Schriftgröße angeboten.
- Speicherung bleibt sparse und abwärtskompatibel: Nur bearbeitete Felder werden geändert, explizite historische Design-Fallbacks und gleichlautende individuelle Werte bleiben erhalten, Standard setzt nur das betreffende Größenfeld zurück. Keine Änderungen an Renderer, Live-Ausgabe oder bestehenden Einstellungen allein durch Öffnen des Dialogs.
- Regression: 430 Tests, 389 bestanden, 41 umgebungsbedingt übersprungen; 23 gezielte Lied-Einstellungstests, 21 bestanden und 2 native GUI-Tests übersprungen. Pixelanzeige, Vererbung, Design-Fallback, Feld-Reset, Abhängigkeiten, Validierung und Abbruch in simulierten Dialogabläufen geprüft. Native Darstellung auf macOS und Windows noch nicht visuell geprüft. Kein neuer Installer.

## Unveröffentlicht – Automatische ChurchTools-Liedvorschau

- Beim Anwählen eines CT-Liedes lädt die Bibliothek dessen SNG-Text nach kurzer Entprellung automatisch im Hintergrund. Bei mehreren Dateien wird ein vom Katalog angegebenes Standardarrangement bevorzugt, sonst die erste verfügbare SNG. Dateiname/Arrangement werden in der Vorschau genannt; „Liedtext neu laden“ ermöglicht die erneute Abfrage oder Auswahl eines anderen Arrangements.
- Auswahlwechsel und Fensterschließung brechen veraltete Vorschauabrufe ab bzw. verwerfen deren Ergebnis. Nur das ausgewählte Lied wird abgerufen, keine Massendownloads. Bereits geladene Texte werden bis zur Katalogaktualisierung im Arbeitsspeicher wiederverwendet; kein dauerhafter Bibliotheksimport oder Live-Schalten durch die Vorschau. Hinzufügen oder Bearbeiten während der ersten Abfrage wartet auf das gewählte Lied; fehlende SNG, Netzwerk- und Berechtigungsfehler werden im Vorschaufeld angezeigt.
- Die Auswahl autorisiert ausschließlich die temporäre Lesevorschau dieser einen CT-SNG (maximal 4 MiB). Bestehende Schutzmechanismen für HTTPS, Weiterleitungen, Dateigröße und vollständige Übertragung bleiben erhalten; die separate Download-Bestätigung des Ablaufimports, der Eventanhänge und der Schreibvorgänge ist unverändert. CT-Dateiherkunft und Hash bleiben für Bearbeiten/Zuordnen erhalten; lokale Liedvorschau bleibt unverändert.
- Regression: 423 Tests, 382 bestanden, 41 umgebungsbedingt übersprungen (9 gezielte Vorschautests, 8 bestanden, 1 native GUI übersprungen). Simulierte HTTP-Transfers, Auswahlwechsel, Entprellung, Cache, Hinzufügen während des Abrufs, Fehlerfälle und Sicherheitsgrenzen geprüft. Keine Live-Verbindung zur tatsächlichen CT-Instanz und keine native macOS-/Windows-GUI getestet. Kein neuer Installer.

## Unveröffentlicht – Windows-Tastenkürzel ohne fälschliches Alt

- Die Windows-Tk-Ereignismaske unterscheidet Num Lock (0x8) und echtes Alt (0x20000). Num Lock, Caps Lock und Scroll Lock verändern weder die erfasste Belegung noch das Auslösen oder die Anzeige von Tastenkürzeln. Absichtlich belegte Alt-Kombinationen bleiben erhalten, macOS/Linux bleiben unverändert.
- Bereits falsch gespeicherte Alt-Kombinationen lassen sich unter Einstellungen → Tastenkürzel durch erneutes Erfassen korrigieren. Hinweis im Windows-Dialog; keine automatische Änderung absichtlicher Alt-Belegungen.
- Regression: 414 Tests, 374 bestanden, 40 umgebungsbedingt übersprungen; 7 Tastenkürzeltests erfolgreich. Windows-Ereignismasken und Dispatcher mit simulierten Zuständen geprüft, kein nativer Windows-Tastaturtest. Kein neuer Installer.

## Unveröffentlicht – Sichtbare Ablaufdateien beim Speichern

- Eigener Speicherdialog im Worship-Studio-Design statt des plattformabhängigen Dateifilters. ZIP-, JSON- und COL-Dateien im gewählten Ordner werden gleichzeitig mit Dateiname, Format und Änderungsdatum angezeigt. Ein Klick übernimmt den Namen und das passende Speicherformat; COL bleibt ein reines Importformat.
- Standard ist weiterhin das portable ZIP mit Liedern und Medien. Vorhandene Zieldateien werden erst nach ausdrücklicher Bestätigung ersetzt. Der zuletzt erfolgreich verwendete Zielordner bleibt in den Benutzereinstellungen erhalten.
- Regression: 412 Tests, 372 bestanden, 40 umgebungsbedingt übersprungen (8 gezielte Tests, davon 7 bestanden und 1 GUI-Test übersprungen). Dateiauflistung, Namensprüfung, beide Speicherformate, Ordnerpersistenz, Abbruch und fehlgeschlagener Export geprüft. Native GUI auf Mac/Windows noch nicht getestet. Kein neuer Installer.

## Unveröffentlicht – KI-Liedassistent mit Karaoke-Textverfolgung

- Aktuelle Textposition ausschließlich in der mittleren Folienübersicht: bereits bestätigte Textzeilen gedimmt, aktuelle Zeile grün hinterlegt, Fortschrittsbalken sowie nächste/vorgeschlagene Folie gelb markiert. Bildregie und Beamer-/Stage-Reihenfolge bleiben erhalten. Nur Canvas-Elemente der Bedienoberfläche werden bei Positionsänderungen aktualisiert, keine Neuberechnung sämtlicher Folien oder Änderung der tatsächlichen Ausgabe.
- Lokale Whisper-Gesangsauswertung mit Wortzeitstempeln, erste Auswertung ab 2,5 s, neue Fenster ab 1,5 s, bis zu 5 s Kontextüberlappung. Abgleich gegen vorhandene Liedabschnitte; präzise Wortposition, Wiederholungen, eindeutige Folgevorschläge. Bei eindeutiger letzter Zeile unter Berücksichtigung frischer Zeitstempel und gemessenem Tempo kann das Ende maximal ein Wort vorausschauend erkannt werden; keine Weiterschaltung aufgrund eines stummen Timers. Unsichere/alte Transkripte, mehrdeutige Refrains, fehlende Zeitstempel und letzte Folie bleiben geschützt.
- Manuell: Textverfolgung; KI-Assistent: Vorschläge übernehmen; Vollautomatik: bestätigte nächste Ablauf-Folie live. Abweichende nicht-sequenzielle Abschnitte nur per manueller Bestätigung. Wechsel der Live-Folie/Modus, abgewählte Präsentation, freigegebene Ausgaben, Stoppen und veraltete Vorschläge verhindern alte automatische Aktionen. KI-Bedienleiste über der Folienübersicht inkl. Pause/Manuell und Audio/KI-Einstellungen; Assistentenfenster kann währenddessen verborgen und wieder geöffnet werden.
- Regression: 404 Tests, 365 bestanden, 39 umgebungsbedingt übersprungen; synthetische Textausrichtung, Zeitstempel, vorausschauender Wechsel, Wiederholung, falsche/alte Abschnitte, manuelle Eingriffe, Canvas-Markierung, simuliertes Mikrofon und Whisper geprüft. Keine echte Gesangs-/Mikrofonmessung oder native GUI auf Windows/macOS vorliegend. Keine wortgenaue Karaoke-Synchronität zugesichert. Kein neuer Installer.

## Unveröffentlicht – Bibel-Livehörfunktion schneller und toleranter

- Bibel-Spracherkennung verarbeitet erste Audiodaten ab 2 statt 4 Sekunden, neue Fenster ab 1,5 statt 3 Sekunden, mit bis zu 4,5 Sekunden Überlappung und maximal 9 Sekunden Puffern. Weniger wiederholte Whisper-Auswertung, kürzere VAD-Pausen, bis zu vier CPU-Threads; bestehendes lokales Whisper-Base-Modell bleibt installiert. Status zeigt die jeweilige Auswertungsdauer. Liedassistent behält seine eigenen Zeitparameter.
- Deutsche Bibelbuch-Varianten, nummerierte Briefe, gesprochene Zahlen (auch getrennte Zahlwörter), Kapitel-/Vers-Verbindungswörter und eindeutige kleine Buchnamen-Tippfehler werden erkannt. Fuzzy-Erkennung nur mit erkennbarem Kapitel-/Vers-Kontext und eindeutigem Treffer; keine automatische Wahl zwischen nummerierten Büchern. Benachbarte Transkripte werden nur bei tatsächlicher gemeinsamer, bibelstellenartiger Wortfolge verbunden.
- Vorschläge durch installierte Übersetzung validiert; bei ungültiger Stelle verständlicher Status. Neuere präzise Vorschläge aktualisieren die automatische Auswahl, ohne manuell bearbeitete Stellen zu überschreiben; Wiederholungen und abgeschnittene Kapitelvorschläge verdrängen keine kürzlich erkannten präziseren Stellen. Keine automatische Live-Ausgabe; alles lokal.
- Regression: 394 Tests, 355 bestanden, 39 umgebungsbedingt übersprungen; 20 gezielte Bibeltests (19 bestanden, 1 GUI übersprungen), synthetische Transkripte, Audiopuffer, simulierte Mikrofon-/Whisper-Auswertung, Validierung und manuelle Eingaben geprüft. Reale Whisper-Geschwindigkeit, Genauigkeit und Mikrofonbetrieb auf Mac/Windows nicht lokal geprüft. Kein neuer Installer.

## Unveröffentlicht – Optionales Liveschalten per Einzelklick

- Checkbox „Ein Klick schaltet Folien live“ direkt unter der Folienübersicht. Standardmäßig aus; im aktivierten Zustand schaltet ein einzelner Linksklick auf eine Folie (Kachel oder Liste) unmittelbar live. Doppelklick löst dann nicht erneut aus. Klick auf leeren Bereich, Rechtsklick, reine Tastaturauswahl und Auswahl im Ablaufplan bleiben ohne automatische Liveschaltung.
- Einstellung wird in den bestehenden Update-sicheren Benutzereinstellungen gespeichert; bei Speicherfehler wird der alte Zustand wiederhergestellt. Umschalten selbst verändert die Live-Ausgabe nicht. Der Hinweis unter dem Kästchen zeigt den aktiven Modus.
- Regression: 390 Tests, 351 bestanden, 39 umgebungsbedingt übersprungen; Einzel-/Doppelklick, Leerbereich, Tastaturauswahl, beide Darstellungen, Speicherfehler und Einstellungsübernahme geprüft. Native GUI nicht lokal geprüft. Kein neuer Installer.

## Unveröffentlicht – Playback im Ablaufplan sichtbar

- Liedpositionen mit zugeordnetem Audio erhalten eine eigene violette Playback-Kennzeichnung mit Play-Symbol und dem Namen der Audiodatei. Bei schmaler Ablaufspalte hat die Kennzeichnung Vorrang vor dem Dateinamen.
- Bildregie, SNG-Fehlermeldungen, Ausgabebeschränkung und Liedfarbe bleiben unabhängig sichtbar. Zusätzliche Zeile fließt in Zeilenhöhe, Scroll- und Drag-/Drop-Berechnung ein. Wechseln/Trennen des Playbacks aktualisiert die Kennzeichnung über die bestehende Ablaufaktualisierung. Keine Änderung der Audio-/Live-Steuerung.
- Regression: 388 Tests, 349 bestanden, 39 umgebungsbedingt übersprungen; Canvas-Aufrufe, helles/dunkles Design, schmale Spalten, Bildregie, Ausgabehinweise, Zeilenpositionen und Trennen geprüft. Native GUI nicht lokal geprüft. Kein neuer Installer.

## Unveröffentlicht – Feste Bildschirmreihenfolge bei Bild-Lied-Kombinationen

- Folienübersicht reserviert für gemischte Bild-Lied-Abläufe durchgehend Beamer oben und Stage unten, unabhängig von Profilreihenfolge, Anzeigenamen, Bildzuordnung oder Bildwechsel. Auch bei „Kein Bild“, Schwarz und Liedtext auf beiden Ausgaben bleiben die beiden Positionen stabil.
- Reine Liedansicht, dauerhaft abgewählte Ausgaben und identischer Inhalt ohne Bild-Lied-Wechsel behalten die kompakte Darstellung. Tatsächliche Live-Ausgabe bleibt unverändert. Weitere Ausgaben werden nach den beiden festen Plätzen gruppiert.
- Regression: 386 Tests, 347 bestanden, 39 umgebungsbedingt übersprungen; Reihenfolge vor, während und nach Bildwechseln, schwarze Folien, umbenannte/umgeordnete Profile und Einzelauswahl geprüft. Native GUI nicht lokal geprüft. Kein neuer Installer.

## Unveröffentlicht – Kompakte Audiosteuerung und Spulen

- Lautstärkeregler der Audio-Steuerleiste entfernt; Audio nutzt die Systemlautstärke, Videoeinstellungen bleiben unverändert. Kompakte farbige Pegelanzeige mit grünen, gelben und roten Segmenten.
- Laufzeit, Gesamtdauer und Restlaufzeit; Positionsleiste zum Klicken/Ziehen vor dem Start, während der Wiedergabe oder im pausierten Zustand. Pfeiltasten bei fokussierter Positionsleiste springen fünf Sekunden. Liedfolien bleiben unabhängig steuerbar. Start, Pause, Weiter, Stopp und Wiederholung bleiben erhalten.
- Spulen öffnet den PCM-Decoder im Hintergrund erneut und verwirft Samples bis zur Zielposition; bei unbekannter Dauer bleibt die Positionsleiste deaktiviert. Bei langen Dateien kann das Spulen entsprechend etwas dauern.
- Regression: 385 Tests, 346 bestanden, 39 umgebungsbedingt übersprungen; Laufzeit, Pegel, Wiedergabeposition, pausiertes Spulen und Sample-genauer Einstieg mit Testdaten geprüft. Native GUI, realer Ton und PyAV-Wiedergabe nicht lokal geprüft. Kein neuer Installer.

## Unveröffentlicht – Hintergrund je Ausgabegerät

- Einstellungen → Bildschirme / Ausgaben: Standard (bisher), Hintergrund randlos und Nur Schrift (weiß auf schwarz) für jedes Ausgabeprofil separat. Persistiert über die stabile Ausgabe-ID, alte Profile bleiben unverändert.
- Randlos füllt bei Lied-/Bibel-/Text-/projizierten Überschriften die ganze physische Bildschirmfläche mit der gewählten Farbe; dekorative Liedhintergrundbilder werden bildfüllend beschnitten. Schriftlayout bleibt unverzerrt im bisherigen 16:9-Bereich. Nur Schrift setzt Text und Liedvorschau auf Weiß/Schwarz, blendet dekorative Liedhintergrundbilder aus und färbt keinen Desktop transparent. Konfigurierte Uhr bleibt unabhängig.
- Bildregie mit ausdrücklich zugeordneten Bildern, Kombinationen, eigenständige Bilder, Videos, Countdown, Vorlagen und PowerPoint behalten ihren bisherigen Bildmodus. Einstellungen wirken ab der nächsten Live-Schaltung; Vorschau und Live-Monitor berücksichtigen unterschiedliche Ausgabeprofile.
- Regression: 382 Tests, 343 bestanden, 39 umgebungsbedingt übersprungen; Profil-Persistenz, 4:3-Ausgabe und Vorschau-Schirmfläche, Textfarbe, Medien-Ausnahmen, Live-Bildregie geprüft. Reale Beamer/Windows-/macOS-Darstellung noch nicht getestet. Kein neuer Installer.

## Version 0.17.42 (macOS arm64 Preview) – Build beauftragt

- Bibelmodule: ausgewählte lokal installierte Übersetzung über „Ausgewählte Übersetzung als XML exportieren …“ als UTF-8 Zefania-XML speichern; Dateiname und Zielordner frei wählbar. Kein Export anderer Module oder der Liedbibliothek.
- Vollständige gespeicherte Buch-, Kapitel- und Versnummern sowie Texte, Originaltitel, Anzeigename und vorhandene Rechte-/Quelleninformationen. XML wird vor dem atomaren Speichern durch erneuten Import geprüft; fehlgeschlagene Exporte lassen vorhandene Dateien unverändert. Datenbank bleibt unverändert.
- Regression: 376 Tests, 337 bestanden, 39 umgebungsbedingt übersprungen. Vier Exporttests inklusive 31.680 synthetischer Verse, Wiederimport, Altbestand ohne Metadaten und Fehlerfall. Original-Schlachter-2000-Daten und native Mac-Oberfläche lokal nicht geprüft.
- Nur Mac Apple Silicon DMG beauftragt; enthält auch die Liedkorrekturen aus 0.17.41.

## Version 0.17.41 (Windows x64 Preview) – Build beauftragt

### Liedabschnitte und Abspielreihenfolge getrennt

- SNG-Import und bereits gespeicherte Abläufe: aufeinanderfolgende verschiedenartige Textteile gleicher Überschrift werden in Originalreihenfolge zu einem vollständigen Abschnitt zusammengefasst. Identische Wiederholungen verwenden eine gemeinsame Textdefinition und bleiben als separate Einträge in der Abspielreihenfolge erhalten.
- Liededitor zeigt jeden logischen Abschnitt einmal links; rechts lassen sich Wiederholungen weiterhin hinzufügen, entfernen und verschieben. Auch Live-/Vorschau, Kombinationen, Lied-Einstellungen und Bildregie nutzen die normalisierten Texte. Die individuelle maximale Zeilenzahl pro Folie bleibt wirksam.
- Nicht eindeutig zusammengehörige, verschiedene Textvarianten gleicher Überschrift bleiben mit eindeutiger Variantenbezeichnung erhalten. Bereits absichtlich unterschiedlich benannte Abschnitte werden nicht umbenannt.
- Regression: 372 Tests, 333 bestanden, 39 umgebungsbedingt übersprungen. Nachgestelltes Musical-Lied mit 4 Textabschnitten und 7 Abspielpositionen, SNG-Roundtrip, vollständige Texte, optionale Seitenteilung und explizite Wiederholungen geprüft. Original-SNG und native GUI nicht vorliegend/geprüft. Bestehende indexbasierte Bildregie-Zuordnungen bei geänderter Folienzahl kontrollieren. Windows-Setup beauftragt; keine neue macOS-DMG.

## Version 0.17.40 (macOS arm64 / Windows x64 Preview) – Build beauftragt

- Weiterer Build-Fix: Der PDF-/PowerPoint-Vorschautest wartet begrenzt auf den asynchron gelieferten Bildframe und beendet die App noch im temporären Testdatenordner. Unerwartete modale Fehlerdialoge führen zu Testfehlern statt Blockade. Installer-Tests liefern bei Hängern Stacktraces und haben ein separates 8-Minuten-Limit.

- Build-Korrektur: PowerPoint-Test simuliert Windows-Presenter mit Mock; ersetzt nur den Thread-Adapter des Testmoduls, nicht global threading.Thread. Prüft auch das Beenden des Presenter-Dienstes. Der native Presenter-Code bleibt unverändert. Der GUI-Test für die ChurchTools-Veranstaltungsliste zeigt das Besitzerfenster an, damit Windows die tatsächliche Canvas-Breite meldet; der ursprüngliche GUI-Fehler konnte wegen des abgebrochenen Testlaufs nicht vollständig ausgewertet werden.

### Änderungsdatum der ChurchTools-Ablaufpläne

- Veranstaltungswahl zeigt unter dem Veranstaltungstermin „Zuletzt geändert: TT.MM.JJJJ · HH:MM Uhr“ (lokale Systemzeit). Ausschließlich das Änderungsdatum aus den Metadaten des Ablaufplans; kein Ersatz durch das Veranstaltungs- oder Erstellungsdatum.
- Metadaten werden im Hintergrund mit bis zu drei parallelen Leseabfragen geladen. Auswahl und Suche bleiben bedienbar; Aktualisieren verwirft alte Ergebnisse, Schließen stoppt weitere Abfragen. Kein Dateiimport, keine Änderung in ChurchTools.
- Fehlende Abläufe, fehlende Berechtigungen und nicht verfügbare Zeitangaben werden unterschieden.
- Regression: 361 lokale Tests, 322 bestanden, 39 umgebungsbedingt übersprungen (einschließlich neuer GUI-Prüfung). Prüfung mit realer ChurchTools-Instanz und nativer Fensterdarstellung offen.

### ChurchTools-Download-Auswahl

- Gemeinsamer Download-Dialog im hellen und dunklen Worship-Studio-Stil: übersichtliche, farblich nach Dateityp gegliederte Dateizeilen mit Dateiname, Zweck, Größe, Quelle und gegebenenfalls Weiterleitungsziel. Lange Namen und Quellen umbrechen; Liste scrollbar.
- Alle Dateien vorausgewählt, einzelne Dateien abwählbar, Alle auswählen / Alle abwählen. Auswahlanzahl und bekannte Gesamtgröße werden unmittelbar aktualisiert; unbekannte Größen bleiben ausdrücklich gekennzeichnet.
- Feste Aktionsleiste mit Download-Anzahl und Abbrechen; keine Zustimmung durch Schließen, leere Auswahl bleibt von Abbruch unterscheidbar. Downloadprüfung und Freigabe unverändert.
- Regression: 356 lokale Tests, 318 bestanden, 38 umgebungsbedingt übersprungen; GUI-Regression für Vorauswahl, Einzel- und Sammelauswahl, Abbruch, Dark Mode und Wiederherstellung des modalen Grabs ergänzt. Native visuelle Prüfung steht aus.

### Audio-Bedienung und direkte Tonausgabe

- Steuerung im mittleren Präsentationsbereich, schon beim Auswählen eines Audios oder eines Liedes mit Playback sichtbar. Abgerundete Start-/Pause-/Stopp-Schaltflächen im Worship-Studio-Stil; Laufzeit, Pegel, Lautstärke, Loop und tatsächlich verwendetes System-Ausgabegerät.
- Reine Audiodateien werden nicht mehr mit dem Video-Player abgespielt. PyAV dekodiert PCM, PortAudio/sounddevice gibt die Samples über das Standard-Ausgabegerät aus. Geräte-/Decoderfehler werden als Fehler angezeigt; keine scheinbar erfolgreiche Wiedergabe ohne Samples.
- Audio bleibt bei bloßer Auswahl und Folienwechsel erhalten. Start ist vor dem Live-Schalten möglich; keine Änderung der sichtbaren Folie. Andere Live-Positionen stoppen den Ton weiterhin.
- Regression: 337 lokale Tests, 300 bestanden, 37 umgebungsbedingt übersprungen; echter PyAV-Decoder mit messbarem PCM-Signal und simuliertem Audio-Gerät über Windows Actions. Physische Tonausgabe am Zielgerät nicht überprüfbar.

## Version 0.17.39 (macOS arm64 / Windows x64 Preview)

Ausgabesteuerung: gespeicherte Optionen für Startöffnung, Schwarzstart ohne Uhr, Vordergrund und Verhalten beim Minimieren. Automatisch nur eindeutig zugewiesene angeschlossene Sekundärdisplays übernehmen; Hauptdisplay und manuelle Fenster schützen. Ausgaben übernehmen/freigeben rechts neben der Liveansicht. Native PowerPoint-Wiedergabe startet hinter einer schwarzen Abdeckung: erst nach bestätigter randloser Positionierung (Windows mit HWND-Geometrieprüfung) freigeben, bei Fehler geschlossen halten und erneut prüfen. Office-Startdauer, Z-Order und macOS-Spaces nur mit realer Hardware/Office abschließend prüfbar.

Mittlerer Folienbrowser: schwarze und inaktive Ausgaben neben Liedtext oder Bild ausgeblendet. Unterschiedliche tatsächliche Inhalte (Bild/Liedtext) bleiben getrennt; rechts und im Ablaufplan bleibt die Ausgabeauswahl sichtbar.

Bildvorschau und Folienkacheln: Dateien werden in separaten Hintergrundthreads dekodiert und auf Vorschaugröße reduziert; Auswahl hat Vorrang vor Kacheln. Begrenzter LRU-Cache mit Änderungsprüfung, keine veralteten Bilder nach schnellem Positionswechsel. Live-Bildqualität und Ausgaberouting bleiben unverändert. Hardware-Messung unter Windows steht aus.

Native PowerPoint-Ausgabe: alle ausgewählten Ausgaben berücksichtigen, bevorzugt Beamer als Originalausgabe. Windows: randloses Präsentationsfenster, während der Wiedergabe registrierte Presenter-Tasten Bild auf/ab, Spiegelung des Präsentationsfensters auf Zusatzbildschirme; Standbild bei fehlendem Frame. macOS-Zusatzausgaben zeigen die Folienvorschau. Physische Presenter-, Video- und Mehrmonitor-Tests mit installiertem Office stehen noch aus.

## Version 0.17.38 (macOS arm64 / Windows x64 Preview)

- macOS-Kontextmenü: tatsächliche Position nach Aqua-Map berücksichtigen, Scrollbereich bei Verschiebung unter die Menüleiste begrenzen; GUI-Test benutzt den real nutzbaren Arbeitsbereich.

### Vorschau oberhalb der Live-Ausgabe

- Rechte Monitorleiste: Vorschau mit Überschrift und Ausgabezuordnung oben, Live-Bild mit Live-Status und zugehöriger Audio-/Mediensteuerung unten. Beide Bildflächen behalten dieselbe Größenverteilung; Bildregie und tatsächliche Ausgaben bleiben unverändert.
- Lokale Regression: 332 Tests, 296 bestanden, 36 umgebungsbedingt übersprungen; Reihenfolge und Zuordnung der Widgets werden zusätzlich im Windows-GUI-Test geprüft.

### Audio und Lied-Playback

- Audio (MP3, WAV, M4A, AAC, OGG, FLAC) ohne Bildschirmausgabe abspielen. Eigene Start-, Pause-/Weiter- und Stopp-Tasten, Lautstärke und Loop; keine Veränderung der sichtbaren Folie durch den Audiotransport.
- Rechtsklick auf Lied: Playback aus Ablauf, Medienbibliothek oder Datei zuordnen. Rechtsklick auf Audio: mit Lied kombinieren. Ersetzen/Trennen stellt das bisherige Audio als Einzelposition wieder her. Playback bleibt im gespeicherten Ablauf und ZIP-Paket enthalten.
- Lied live schalten bereitet Playback vor; Start bewusst manuell. Folienwechsel innerhalb desselben Liedes startet oder stoppt den Ton nicht. Wechsel zu einer anderen Live-Position, Schwarz oder Programmende beendet laufendes Audio.
- Regression: 332 lokale Tests, 296 bestanden, 36 plattform-/GUI-/Decoder-bedingt übersprungen; Windows-GUI und echter FFpyplayer-Decoder über Actions. Physische Tonausgabe auf Endkundengeräten nicht lokal verifiziert.

### kompakte Folienübersicht bei mehreren Ausgaben

- Eine Liedkachel pro Folie, auch bei unterschiedlicher Schriftgröße, Position, Überschrift oder sonstiger Darstellung je Bildschirm; Beamer bevorzugt, bei ausschließlich Stagemonitor dessen Layout.
- Bildregie: Vorschauen nur nach tatsächlichem Hauptinhalt gruppieren (Liedtext, Bild, Bild mit Liedtext, Schwarz, keine Ausgabe). Identische Inhalte zusammenfassen, nicht zugewiesene Ausgaben nicht zusätzlich zeichnen. Vererbte Bilder und Rückkehr zum Liedtext pro Folie berücksichtigen.
- Live-/Ausgabevorschau und tatsächliche Ausgabeformatierung unverändert; die kompakte Darstellung betrifft die mittlere Folienübersicht.
- Regression: 326 lokale Tests, 291 bestanden, 35 plattform-/GUI-bedingt übersprungen; Windows-GUI-Prüfung über Actions. Vorherige Windows-Regression für die Einstellungspersistenz und Kontextmenüs erfolgreich.

### Einstellungen bei Updates erhalten

- Unveränderte versionenunabhängige Benutzerablage: ~/.worship-studio (Windows und macOS), getrennt von den Installationsdateien. Bibliothek, Medien, Ablauf und ChurchTools-Verbindung bleiben dort; Lizenzdatei bleibt am bisherigen Ort.
- Speichern erhält auch zusätzliche Einstellungsfelder. Primäre Einstellungen und aktuelle Sicherung werden atomar geschrieben; beschädigte Dateien werden bei Wiederherstellung archiviert. Ohne lesbare Sicherung kein stilles Zurücksetzen.
- Fenstergröße, maximierter Zustand (Windows), Spaltenbreiten und Audioquelle/Eingangskanal je Sprachassistent bleiben erhalten. Fehlende Audiogeräte werden nicht still durch neue gespeicherte Zuordnungen ersetzt; keine automatische Mikrofonaktivierung.
- Windows-Kontextmenü: eigener Grid-Bereich für die Scrollleiste und erneute Messung nach dem Einblenden; vorheriger Windows-GUI-Test meldete eine nicht sichtbare Scrollleiste.
- Regression: 324 lokale Tests, 290 bestanden, 34 plattform-/GUI-bedingt übersprungen; erneute Windows-GUI-Prüfung über Actions.

### sichtbares Kontextmenü auch am Bildschirmrand

- Rechtsklick im Ablauf und in der Liedbibliothek: Menü innerhalb des nutzbaren Arbeitsbereiches des angeklickten Monitors positionieren (Windows-Taskleiste, macOS Dock/Menüleiste, negative Monitorpositionen).
- Bei Bedarf nach oben oder links öffnen. Lange Menüs werden auf die verfügbare Höhe begrenzt und bleiben scrollbar; Titelbearbeitung passt die Menügröße erneut an.
- Regression: 317 lokale Tests, 284 bestanden, 33 plattform-/GUI-bedingt übersprungen; Windows-GUI und native Monitorabfrage über Actions.

## Version 0.17.37 (macOS arm64 / Windows x64 Preview) – Überschriften je Liedausgabe

- Lied-Einstellungen: direkte Zeilen für alle konfigurierten Ausgaben (Beamer, Stage, Zusatz und weitere), mit Ein/Aus, Standard-Vererbung und Anzeige der tatsächlich wirksamen Abschnittsüberschrift.
- Explizite Abschnittsüberschriften-Einstellungen haben Vorrang vor früher gespeicherten Ablauf-Überschrift-Flags; der Bildschirmstandard berücksichtigt die bestehenden Flags weiterhin. Liedtitel bleibt unabhängig einstellbar.
- Vorschau und Live verwenden dieselbe Entscheidung. Bestehende laufende Ausgabe bleibt beim Speichern unverändert; Änderung greift beim nächsten Live-Schalten.
- Regression für alte Ablauf-Einstellungen, Ausgabe-Vererbung, Speichern/Abbrechen und getrennte Vorschau/Live-Ausgaben. Lokal: 310 Tests, 279 bestanden, 31 ohne GUI übersprungen; Windows-GUI-Prüfung über Actions erfolgreich abgeschlossen.

## Version 0.17.36 (macOS arm64 / Windows x64 Preview) – schnellerer Folienwechsel bei getrennter Bild-/Liedausgabe

- Statische Bilder werden zwischen Beamer, Vorschau und Liedfolien wiederverwendet; Änderungen an der Bilddatei invalidieren den begrenzten Cache. Ein unverändertes Beamerbild bleibt stehen.
- Liedtext wird nur für Ausgaben berechnet, die ihn anzeigen. Schriftmessungen werden innerhalb derselben Tk-Instanz wiederverwendet. Live-Ausgaben werden vor der Vorschau aktualisiert; bei Folienwechseln werden nur Auswahl- und Live-Markierungen statt sämtlicher Folienkacheln gezeichnet.
- Regressionstests für Bildcache, getrennte Ausgaben, Schriftmessung, Live-Priorität und Kachelmarkierungen; Lokale Regression: 308 Tests, 277 bestanden, 31 ohne grafische Umgebung übersprungen. Beide Installer führen die Regressionstests erneut aus. Reale Latenz am Windows-Mehrmonitorplatz noch nicht gemessen.

## Version 0.17.35 (macOS arm64 / Windows x64 Preview) – umgebrochene SongBeamer-Dateipfade

- Mehrzeilige Delphi-Strings mit `+` und Zeichenkodes wie `#252` korrekt zusammensetzen, selbst wenn `.sng` über zwei Zeilen verteilt ist. Kurze Bildpfade und bisherige einzeilige Angaben bleiben kompatibel.
- Regression für originale COL-Struktur, ZIP, entpackte Ordner, Umlaute und CRLF. Lokale Tests: 302 ausgeführt, 272 bestanden, 30 übersprungen.

## Version 0.17.34 (macOS arm64 / Windows x64 Preview) – portable Ablaufpakete

- ZIP-Import erkennt Worship-Studio-JSON und SongBeamer/ChurchTools-COL; macOS-AppleDouble-Metadaten werden ignoriert. Mehrere echte Ablaufpläne werden klar gemeldet.
- Relative und alte macOS-/Windows-Dateipfade werden anhand eindeutiger mitgelieferter Dateien aufgelöst. Bilder, Audio/Video, Präsentationen und Liedhintergründe werden übernommen; ZIP-Dateien werden nicht in fremde Pfade entpackt.
- Speichern als portables ZIP mit eingebetteten Liedtexten und Medien; JSON bleibt für lokale Abläufe möglich. Fehlende Dateien werden gemeldet statt ungeprüft zugeordnet.
- Lokale Regression: 300 Tests, 270 bestanden, 30 übersprungen; Windows-Testworkflow ohne Installer eingerichtet.

## Version 0.17.33 (macOS arm64 / Windows x64 Preview)

- PowerPoint: Klickanimationen auf der letzten Folie nicht mehr durch den Haltemodus unterdrücken. Statische Endfolien bleiben stehen, Originaldateien und Timing-Bäume bleiben erhalten.
- Windows: native Desktop-PowerPoint-Anbindung über COM, Klickfortschritt, letzte Folie halten, nur eigene Sitzung schließen, Monitorpositionierung und optionale Presenter-Tasten.
- macOS: native Klickanimationen wieder zulassen. Bei externem Präsentationsende Standbild-Rückfall, soweit eine Vorschau verfügbar ist. Ein exakter Klickzähler für die letzte animierte Folie ist auf macOS nicht verifiziert.
- Lokale Regression: 294 Tests, 264 bestanden, 30 übersprungen. Physische Office- und Mehrmonitorprüfung noch ausstehend.
- GitHub Actions baut und prüft DMG (Apple Silicon) und EXE (Windows x64) vor gemeinsamer Preview-Veröffentlichung.

## Version 0.17.32 (macOS-Preview, Apple Silicon)

- Native PowerPoint-Wiedergabe: Weiter-Befehle am Ende lassen die letzte Folie stehen. Gezielter Positionswechsel und Ausblenden beenden die Show. Die Eingangsübergänge und Animationen bleiben erhalten.
- Bei externem Ende wird die letzte Folie als Standbild gehalten, sofern sie als Vorschau verfügbar ist. Direkte PowerPoint-Tastaturbefehle und die physische Mehrbildschirmausgabe sind auf einem Mac mit installiertem Office zu prüfen.
- DMG nur für Apple Silicon (arm64); GitHub Actions führt die Regressionstests und Paketprüfung aus.

## Version 0.17.20 (macOS-Preview, Apple Silicon)

- Bibelauswahl: Kapitel, Buchsuche und Bücher wieder links untereinander; breitere Versansicht rechts mit Buch- und Kapitelüberschrift.
- Auswahlzusammenfassung passt sich der verfügbaren Breite an.
- Lokale Regression: 189 bestanden, 26 übersprungen (einschließlich der neuen grafischen Layoutprüfung); Mac-Runner führt die Tests erneut aus.

## Version 0.17.19 (macOS-Preview, Apple Silicon)

- ChurchTools-Dateien aus dem ausgewählten Arrangement sind maßgeblich; keine automatische lokale Ersetzung beim Online-Import.
- Gemeinsame, vorab bestätigte Download-Liste für Lieddateien und Event-Anhänge.
- Bibelauswahl: Kapitel links, Bücher und Suche rechts.
- Echte ChurchTools-Überschriften kompakt und farblich abgesetzt.
- Lokale Regression: 189 bestanden, 25 übersprungen; macOS-Build führt die Tests erneut aus.

# Worship Studio – interne Testversion

Privater, eigenständiger Quellcode. Keine Originalprogramme, Lied- oder Bibeltexte im Repository.

## Korrektur nach 0.17.31: Letzte native PowerPoint-Folie halten
- Vor jedem Weiter-Befehl wird die tatsächliche aktive Office-Folie abgefragt. Am Präsentationsende bleibt sie live, auch bei wiederholtem Weiterdrücken. Zurück und der gezielte Wechsel zu anderen Ablaufpositionen bleiben möglich.
- Nur in der temporären PPSX-Sitzungskopie werden Schleifen und der automatische bzw. mausgesteuerte Übergang von der letzten gezeigten Folie unterbunden. Bestehende Übergangseffekte, Animationsbäume, Videos, eingebettete Medien und Originaldatei bleiben erhalten. Ausgeblendete Folien, Folienbereiche und benutzerdefinierte Reihenfolgen werden berücksichtigt.
- Wird die Show direkt in PowerPoint beendet, wird das Worship-Studio-Ausgabefenster vor dem Schließen der eigenen Sitzung wieder eingeblendet. Bei bereits bestätigter letzter Folie bleibt deren Standbild als Rückfall erhalten, soweit die Vorschau verfügbar ist. Sonst wird die Ausgabe schwarz. Direkte Office-Tastaturbefehle lassen sich ohne zusätzliche Eingabeüberwachung nicht sicher abfangen.
- Regressionstests und erweiterter optionaler Test mit echtem PowerPoint. Native Mehrbildschirm- und Office-Abnahme stehen noch aus. Kein neuer Release.

## Version 0.17.18 (macOS-Preview): Liedbibliothek und Zuordnung
- Lied-Einstellungen ausschließlich über die Einstellungen statt im Rechtsklick-Menü von Lied- und Kombinationspositionen. Liedtextbearbeitung, Bildregie und Ausgabezuordnung bleiben verfügbar.
- Manuelle Zuordnung fehlender Songs öffnet die vertraute Liedbibliothek mit Suche, Vorschau, lokalen Quellen und ChurchTools, statt des Dateiauswahldialogs. Eine ausdrückliche Zuordnung ersetzt nur die ursprüngliche Position, behält ihren Namen und ihre Routing-Einstellungen und entfernt die Fehlermeldung. Abbruch lässt den Ablauf unverändert. ChurchTools-Herkunft der ausgewählten Lieddatei wird übernommen; ein alter abweichender Schreibziel-Verweis wird entfernt. Automatisches Suchen im verknüpften Liederordner bleibt als separate Option verfügbar.
- Regressionstests für Kontextmenüs, Zielidentität, Quellen, unveränderte Live-Ausgabe und Abbruch. Der macOS-Release-Build erstellt geprüfte DMGs für Apple Silicon und Intel. Native Bedienprüfung mit realem Mikrofon steht weiterhin aus.

## Version 0.17.16 (Preview)
- Installer-Version und Anzeige aktualisiert. Enthält alle nachfolgend beschriebenen Entwicklungsänderungen seit 0.17.15.
- Die macOS-Vorschau für Apple Silicon und Intel wird separat auf dem Release-Zweig gebaut. Die kompatiblen Whisper-Abhängigkeiten sind fest vorgegeben. Sprachmodell ist nicht im Installer enthalten; es wird bei Bedarf und nur nach Bestätigung heruntergeladen. Die Veröffentlichung erfolgt erst nach erfolgreichen Plattform-Builds. Native Abnahme mit Mikrofon und Ausgabebildschirmen steht noch aus.

## Korrektur nach 0.17.16: Bibel-Assistent
- PyInstaller-Multiprocessing-Worker werden vor dem Import von Tk abgefangen, um das unbeabsichtigte Öffnen weiterer Worship-Studio-Fenster durch Hilfsprozesse zu verhindern.
- Explizite macOS-Mikrofonfreigabe beim Start. Audioaufnahme und Pegelkontrolle laufen bereits während Whisper geladen wird. Bei fehlendem Zugriff, stummem Eingang, Modellfehler oder fehlender erkannter Sprache ist der jeweilige Zustand sichtbar. Der letzte erkannte Text wird nur im Arbeitsspeicher angezeigt und beim Stoppen gelöscht. Bibelstellen bleiben Vorschläge; Live-Ausgabe und Ablauf werden nicht automatisch verändert.
- Regressionstests für Worker-Start, Berechtigung, Pegel, Text und Bibelstellen, Stoppen während Modellladen/Erkennung, Neustart und Fehlerbehandlung. Native Prüfung mit gepackter macOS-App, realer Audiohardware und Whisper-Modell steht noch aus. Kein neuer Installer.

## Entwicklungsänderung nach 0.17.15: Gestaltbarer Countdown
- Countdown-Dialog mit direkter Folienvorschau, Auswahl eines optionalen lokalen Hintergrundbilds (beim Speichern in Mediendaten übernommen), Bildanpassung (Füllen, Einpassen, Strecken), Abdunklung und Hintergrundfarbe. Timerzahlen unabhängig davon positionierbar per Maus oder horizontalen/vertikalen Prozentwerten; Schriftgröße, Schriftart, Textfarbe, Fett und Schatten einstellbar. Alte Countdowns bleiben ohne Bild mit mittigen Zahlen, Designschrift und -farben lesbar.
- Gemeinsame Gestaltung für Folienkachel, Vorschau, Live-Monitor und alle gewählten Ausgaben. Bild bleibt während der Timeraktualisierung und beim Verschieben der Zahlen im Canvas erhalten. Bilddateien werden vor der Live-Umschaltung überprüft; ein fehlendes Bild lässt die bisherige Live-Ausgabe unverändert. Gestaltungsänderungen können bei laufendem Countdown bestätigt übernommen werden, ohne bei unveränderter Zeit die laufende Zielzeit zurückzusetzen. Ohne Bestätigung bleibt die laufende Ausgabe unverändert. Bereits kombinierte Bild-/Kamera-Positionen verwenden weiter ihr eigenständiges Kombinationslayout.
- Tests für Layout, Bildanpassung, Position, Persistenz, Bildcache, Timer- und Live-Routing. Native GUI-Abnahme auf Mac/Windows steht aus; keine neue Installer-Veröffentlichung.

## Entwicklungsänderung nach 0.17.15: Lokaler Bibel-Assistent für Predigten
- Über „+ Hinzufügen → Bibel-Assistent (Sprache)“ oder die Bibliothekseinstellungen erreichbar. Expliziter Start und Stopp, wählbares Audio-Eingabegerät und Kanal, deutsche Offline-Spracherkennung mit Whisper Base. Das festgelegte Sprachmodell wird erst nach Bestätigung heruntergeladen, geprüft und lokal vorgehalten; Audio und Transkript werden nicht gespeichert oder an externe Dienste gesendet. Die Erkennung erfolgt im Hintergrund mit begrenztem Audiopuffer.
- Erkennt gesprochene Buchnamen, Kapitel, Verse und Versbereiche einschließlich deutscher Zahlwörter, zeigt deduplizierte Vorschläge mit editierbarer Referenz und Vorschau in einer lokal installierten Übersetzung. Aufnahme in den Ablauf oder Live-Senden nur per ausdrücklicher Bedienung; Live-Senden zusätzlich mit Bestätigung. Beim Schließen der Funktion wird die Aufnahme gestoppt. Erkennungsqualität und Verzögerung hängen von Ton und Rechner ab.
- Installer-Konfiguration ergänzt (Whisper, PortAudio, CPU-Laufzeit und macOS-Mikrofonberechtigung). Parser-, Puffer-, Download- und Routingtests sowie simulierte Aufnahme vorhanden. Reale Audio-, native GUI- und Installer-Abnahme stehen noch aus; keine neue Installer-Veröffentlichung.
 
## Entwicklungsänderung nach 0.17.15: Geburtstagsvorlage gemäß PowerPoint-Original
- Vorlage „Geburtstage“ auf Basis der Designmaße und Farben der bereitgestellten EFK-PowerPoint neu gerendert: dunkelblaue Hintergrund- und Seitenfläche, rote Akzentleiste, Original-Abstände der Überschrift und des Monats/KW-Hinweises, hellgrauer Glückwunschtext, abgerundete rote Datumsfelder, weiße Namen und feine Trennlinien mit dezentem Schatten. Die Original-Torte mit dem exakten PowerPoint-Bildausschnitt und das Original-Gemeindelogo sind hochauflösend an den Referenzpositionen eingebunden. Der Bibelvers steht kursiv und zentriert mit goldfarbener Bibelstelle. Open-Source-Ersatzschrift Carlito Bold/Italic statt proprietärem Aptos; die Vorschau wurde mit der PowerPoint und ihrer eingebetteten Originalminiatur verglichen.
- Bearbeitbare Namen, Geburtsdaten, Monat, KW, Texte, Farben, Torte und Logo bleiben erhalten. Bis zu fünf Geburtstage pro Folie mit den Originalabständen; weitere Einträge auf Folgefolien. Lange Namen und Bibelverse werden passend umgebrochen bzw. verkleinert. Gespeicherte frühere Standardbilder werden ersetzt, individuelle oder bewusst entfernte Bilder bleiben unverändert; Gebetsanliegen verwenden weiter ihr bisheriges Layout. Keine personenbezogenen Daten aus der historischen PowerPoint in Standardvorlage oder Repository übernommen.
- Automatisierte Raster-, Migrations-, Seiten- und Layouttests. Keine native GUI-Abnahme in der Umgebung; kein neuer Installer.

## Entwicklungsänderung nach 0.17.15: Wochenplan gemäß PowerPoint-Original
- Vorlage „Wochenplan“ anhand der tatsächlichen Maße, Schriftgrößen, Farben und Zellaufteilung der Datei 2025_KW45_EFK_Wochenplan(1).pptx neu umgesetzt: eine gemeinsame Titelzeile mit KW und Datumsbereich, acht Tagesspalten, orangefarbene Heute-Spalte, blaue Termine mit kleinen Rhythmusangaben, originales hochauflösendes EFK-Wasserzeichen bei 35 % Deckkraft und ein blassbeiger, abgerundeter Terminbereich mit unterstrichener Überschrift. Die ursprüngliche Zeilenstruktur einschließlich freier Morgen-/Nachmittags-/Abendfelder bleibt erhalten. Carlito Bold (metrisch mit Calibri kompatibel, OFL-Lizenz in den Assets) sorgt für einheitliche Darstellung in Vorschau, Kacheln und Live-Ausgabe.
- Eigene Termine, Kalenderwoche, Jahr, Rhythmen, bevorstehende Termine, Folgefolien und individuelle Farben bleiben bearbeitbar. Gespeicherte alte Standardfarben und das alte verkleinerte Standardlogo werden auf die Originalgestaltung aktualisiert; bewusst abweichende Farben und eigene Logos bleiben erhalten. Historische Mustertermine nur über die bewusste Übernahme; deren besondere Schriftgrößen wurden ebenfalls nachvollzogen. Automatisierte Raster-/Layout- und Migrationstests; Originalfolie und Muster gerendert und optisch verglichen. Geringe Renderabweichungen durch die Ersatzschrift und Rasterung sind möglich. Kein neuer Installer.

## Entwicklungsänderung nach 0.17.15: flüssigere Live-Kamera
- Live-Kamerabilder aktualisieren die bestehende Canvas-Bildfläche statt jedes Mal die ganze Folie, Vorschau und Uhr neu zu zeichnen. Bei gleichbleibender Größe werden vorhandene Tk-Bildressourcen auch in Kamera-/Textkombinationen weiterverwendet. Schnelle bilineare Skalierung nur für Live-Kamerabilder; normale Standbilder behalten die bisherige hochwertige Lanczos-Skalierung.
- Hintergrundaufnahme weiterhin ohne Bildrückstau in der Anwendungswarteschlange. Falls vom Treiber unterstützt: kleiner Aufnahmepuffer und 30 FPS für lokale Kameras, unveränderte Auflösungsstrategie. Live-Aktualisierung zielt auf bis zu 30 FPS einschließlich Verarbeitungszeit; bei leerer Warteschlange wird schneller nach neuen Bildern gesucht. Netzwerk- und Gerätegeschwindigkeit können davon abweichen.
- Regressionstests für Aufnahmeoptionen, Zeitsteuerung, Bildformat, Wiederverwendung des Canvas und Uhr-/Text-Overlays. 177 lokale Tests (155 erfolgreich, 22 GUI-Tests ohne Display übersprungen). Kein physisches Kameragerät im Testsystem; reale Bildrate und Treiberverhalten bleiben zu prüfen. Kein neuer Installer.

## Entwicklungsänderung nach 0.17.15: kompaktere Übersetzungsauswahl
- Die Übersetzungsauswahl bleibt neben ihrer Beschriftung in der bisherigen Zeile und passt ihre Breite moderat an den gewählten Namen an (28–42 Zeichenbreiten). Nur bei extrem langen Namen oder sehr schmalen Fenstern wird der vollständige Name zusätzlich umgebrochen eingeblendet. Fenstergröße und Versansicht entsprechen wieder dem bisherigen Layout. Auswahl, Übersetzungen, Daten und laufende Ausgabe bleiben unverändert. GUI-Regressionstest angepasst; Installer nur auf Aufforderung.

## Entwicklungsänderung nach 0.17.15: vereinfachte Liedvorschau
- Die Vorschau der nächsten Liedfolie zeigt ausschließlich ihre erste nichtleere Liedtextzeile; kein „ALS NÄCHSTES“, keine Vers-/Refrainbezeichnung und keine zweite Textzeile. Lange Zeilen werden in der gemeinsamen Layoutberechnung einzeilig angepasst. Alte Einstellungen für den vollständigen Folientext werden ignoriert. Keine Vorschau bei der letzten Folie oder deaktiviertem Haken. Die Einstellungen für Farbe, Position, Größe, Hintergrund und Geltungsbereich bleiben erhalten; ein einzelner An-/Aus-Haken ersetzt die Textumfang-Auswahl. Aktuelle Live-Ausgaben, Liedtexte und Bildzuordnungen bleiben unverändert. Installer erst auf ausdrückliche Aufforderung.

## Neu in 0.17.15

Vorschauversion auf Basis des aktuellen Branches feature/song-settings. Installer werden weiterhin ausschließlich nach ausdrücklichem manuellem Start erstellt. Physische Audio-/Video- und Mehrbildschirmabnahme steht noch aus.

### Download-Bestätigung
- Jeder ChurchTools-Download (ausgewählter Ablaufplan, Lieddateien, Event-Anhänge, Original-Sicherung und Upload-Verifikation) erfordert unmittelbar vorher eine separate Benutzerbestätigung mit Dateiname, Zweck, Quelle und Größe in Bytes/KiB/MiB. Der Server wird ausschließlich per HEAD und gegebenenfalls einer Verbindungsabfrage nach Headern gefragt; fällt die Größe aus, wird die Dateilisten-Angabe bzw. ausdrücklich „Unbekannt“ mit hartem Downloadlimit angezeigt.
- Abbrechen ist vorausgewählt: kein GET der Datei und kein lokaler Schreibvorgang ohne Zustimmung. Keine dauerhafte Freigabe. Downloads werden erst nach vollständiger Übertragung übernommen; Überschreiten der bestätigten Größe, geändertes Downloadziel und externe Weiterleitung werden blockiert. Abbruch beim Schließen des zuständigen Fensters. Geheimnisse in URL-Abfrageparametern werden nicht angezeigt.
- Die ChurchTools-Liedbibliothek lädt keine Lieddateien mehr automatisch beim Auswählen: „Liedtext laden“, Bearbeiten oder Hinzufügen löst die Bestätigung aus. Abgelehnte Anhänge werden übersprungen; übrige können separat bestätigt werden. Sicherheitsabbruch bei Schreibprüfung löscht das Original nicht. Normale API-Metadaten-/Lizenz-/Verbindungsabfragen und lokale Dateien sind keine Dateidownloads und bleiben unverändert.

### Zentrale Medienbibliothek
- Medien: lokale Bilder, Video (MP4, MOV, WEBM, MKV, AVI, M4V), Audio (MP3, WAV, M4A, AAC, OGG, FLAC), PowerPoint und PDF; Kategorien, Suche, Mehrfachimport und Datei-Drop. Originale bleiben lokal unter media, PPT/PDF werden zusätzlich mit dem bestehenden statischen Folienimport gerendert. Konvertierung ggf. mit installiertem PowerPoint oder LibreOffice. Bilder und Videos zeigen Vorschaubilder, sofern dekodierbar; kein Ton in der Vorbereitung.
- Audio/Video werden als Medienposition über die Ausgabewahl live gesendet. Ein gemeinsamer FFPyPlayer-Decoder spielt Ton einmal am Standard-Audioausgang und die Videobilder auf den ausgewählten Bildschirmen; Audio-Ausgaben bleiben schwarz (konfigurierte Uhr bleibt sichtbar). Live: Pause/Weiter, Stopp, Lautstärke, Loop; Bearbeiten speichert Lautstärke und Schleife je Position. Wechsel zu einer anderen Live-Folie, Ausblenden bzw. Schließen der letzten Medienausgabe beendet den Decoder. Lokale Dateien und Codec-Unterstützung erforderlich.
- Maximal 30 Dateien bzw. 500 MB pro Medienimport; bestehender PowerPoint/PDF-Konverter hat eigene Grenzen, bestehender Ablauf-Drop maximal 200 MB pro Datei. Die Dateien werden wie bisher über lokale Pfade referenziert, nicht in eine exportierte Ablauf-JSON eingebettet. FFmpeg-/SDL-Abhängigkeiten für die manuelle Installer-Erstellung ergänzt; Installer und physische Audio-/Mehrbildschirmabnahme noch ausstehend.

### Zentrale Lied-Einstellungen (Basis 0.17.14)
- Einstellungen → Lieder bündelt Lieddarstellung, Vorschau der nächsten Liedfolie, Abschnittsfarben und Liedbibliothek. Die bisherige Bildschirm-Uhrkonfiguration bleibt unter Bildschirmlayout; von dort führt die Schaltfläche Lied-Einstellungen zur zentralen Seite.
- Standardwerte pro Liedtyp, optionale individuelle Einstellungen pro Ausgabe (stabile ID) und Rechtsklick → Lied-Einstellungen pro Ablauf-Lied, auch beim Liedanteil einer Kombination. Reihenfolge der Vererbung: bestehendes Präsentationsdesign / Überschriften-Ausgabe → globale Liedwerte → globale Ausgabe → einzelne Liedposition → Ausgabe der Liedposition. Die bisherige Überschrift-Schnellwahl Ein/Aus überschreibt weiterhin die Abschnittsbezeichnung, nicht den separat einstellbaren Liedtitel.
- Liedtitel (nie, erste, jede Folie), Vers-/Refrainbezeichnung, Schriftart, Schriftstärke, Text- und Überschriftgröße, Ausrichtung, Seitenrand, Zeilenabstand, automatische Verkleinerung, Textkontur/-schatten und vorhandene Copyright-/CCLI-Angaben. Nächste Folie je Ausgabe: ein/aus, erste Zeile/gesamter Text, Größe, Position, Vorder- und Hintergrundfarbe. Echte Folienvorschau im Dialog mit Beispielinhalt (Standardwerte) bzw. dem jeweiligen Lied (individuell) und Bildschirmwahl. Rücksetzen pro Bereich entfernt die individuellen Werte; Abbrechen verwirft den Entwurf.
- Darstellung: Liedtextfarbe (wahlweise aus dem Präsentationsdesign) und Vorschautextfarbe der nächsten Folie sind unabhängig einstellbar. Beide stehen direkt unter Darstellung; die Vorschautextfarbe ist auch unter Nächste Folie verfügbar. Die separate Vorschau-Hintergrundfarbe bleibt unverändert. Explizite Liedtextfarben gelten auch bei Bildregie und Kombinations-Overlays; ohne eigene Liedtextfarbe bleibt dort die gewohnte weiße Schrift.
- Die zentrale Folienberechnung bleibt für Kacheln, Vorschau und Live-Ausgabe gemeinsam. Abweichende Ausgabeprofile können wie Bildregie in der Mehrbildschirmvorschau kontrolliert werden. Änderungen werden erst beim nächsten bewussten Senden wirksam. Bestehende Pläne und Layouts ohne neue Einstellungen bleiben unverändert; die versweisen Bildzuordnungen bleiben stabil. Der optionale Textzeilen-Grenzwert erzeugt einen Hinweis in der Ablaufprüfung, ohne Liedfolien automatisch umzuteilen. Kombinationsfolien behalten ihren bisherigen Verzicht auf die nächste Liedfolie.
- Automatisierte Tests für Vererbung, Datenvalidierung, Speicherung/Abbrechen, Layout-/Ausgabe-Payload und aktive Präsentation. Native GUI- und Hardware-Abnahme weiterhin nötig. Build und Freigabe erfolgen erst nach erfolgreichem Installer-Workflow.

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

