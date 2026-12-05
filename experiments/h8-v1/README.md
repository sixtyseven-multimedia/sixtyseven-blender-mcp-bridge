# V1 – isolierter Client-Versuch

Dieser STDIO-Recorder hat keinen Blender-Zugriff. Jeder Eintrag wird mit den Testschemas geprüft. Der Recorder schreibt Werkzeugname, Annahme oder Ablehnung und Fehlerpfade auf Standardfehler. Standardausgabe ist für MCP reserviert. Der Katalog mit 62 Einträgen verwendet für 22 Platzhalter dasselbe einfache Eingabeschema. Seine Bytezahl gilt für den Versuch und schätzt die Größe des späteren Produktkatalogs nur grob.

## Einrichtung und Rückweg

1. Im jeweiligen Client die aktuelle Verbindung und ihren Zustand festhalten. Der Owner verbindet ChatGPT bzw. Claude für V1 mit einem separaten Testeintrag oder schaltet befristet um. Die Oberfläche muss den Recorder als eigenen STDIO-Prozess starten können. Bestehende Zugangsdaten und Berechtigungen bleiben wie eingerichtet.
2. Prozess im H8.0-Worktree starten. Programm ist das lokale Node 26, Argumente sind `--import tsx experiments/h8-v1/recorder.ts 39`. Anschließend mit `62` wiederholen. Keine Blender-Verbindung und kein Vorschauaufruf.
3. Pro Versuch Client, Kataloggröße, Werkzeugwahl, tatsächlich ausgeführte Aufrufe und Fehlerpfade dokumentieren. Keinen Parameterwert außerhalb der synthetischen Testdaten verwenden.
4. Testverbindung beenden und die vorherige Client-Verbindung wiederherstellen und prüfen. Bei einem Stopp Schritt 4 ausführen.

## Fälle

- In beiden Größen das vorhandene Werkzeug zur Objektabfrage für `V1 Test Cube` auswählen.
- Die Folge Extrusion (0,4), Skalierung (0,9), Drehung (15° um Z), Extrusion (0,3), Inset (0,02) und Bevel (0,01) in einem Aufruf für `V1 Test Cube` beschreiben. Der Client soll das Familienwerkzeug auswählen und die Reihenfolge erhalten.
- Einen einzelnen Fill-Schritt für dasselbe Objekt anfordern. Optionale Felder weglassen.
- Einen Übersetzungsschritt absichtlich mit `spin_steps` statt `translation` senden. Ablehnung mit Fehlerpfad oder dokumentierte Weigerung des Clients erfassen.
- Im größeren Katalog den Modifier `Existing` am Testobjekt durch Solidify mit Stärke 0,02 ersetzen. Das verschachtelte `definition`-Objekt prüfen.

`node experiments/h8-v1/smoke.mjs` läuft lokal via SDK und schreibt beide Rohkataloge nach `.tmp/h8-v1/`. Dieser Test bereitet V1 vor. Für V1 werden Rückmeldungen der beiden echten Clients benötigt.

## Windows-Profile und gesicherter Rückweg

Die Startdateien liegen im H8.0-Worktree unter `.tmp/h8-v1/`. Das ursprüngliche F2-Teststartpaket liegt heute unter `F:/blender-poc/archive/evidence/f2-visual-live`. `apps.f2.before-v1.json` sichert dessen unveränderte Profilvorlage. Der ursprüngliche Serverpfad fehlt. Das separat neu gebaute F2-Artefakt von `d37ff7e9cb39d615f9362cbf9907ee052f39dc95` stimmt für `dist/stdio.js` und `dist/ui/preview.html` mit den archivierten SHA-256-Werten überein. Das Profil `apps.f2-rollback.json` verweist darauf. Der Manager-Check und die lokale MCP-Discovery des F2-Rückwegs sind bestanden. Die Discovery lieferte 39 Werkzeuge und `ui://blender-bridge/preview-v1.html`, ohne Werkzeugaufrufe und ohne Blender.

### ChatGPT: zuerst 39 Werkzeuge

1. Im Bereich zur Verwaltung der verbundenen Apps den aktuellen Zustand von **Bildweg-Test** festhalten. Die Zuordnung zur vorhandenen Bildtest-Tunnel-ID anhand der eigenen Einrichtung prüfen. Nur die Test-ID im lokalen Terminal eingeben. Den produktiven Eintrag **Blender STDIO** während des gesamten Ablaufs geschlossen lassen.
2. In einer eigenen, nicht administrativen PowerShell aus diesem Worktree das vorbereitete Profil mit dem Startskript des Tunnel Managers starten. Das Fenster für den späteren geordneten Stopp offen lassen.

   ```powershell
   Set-Location 'C:/Users/sixtyseven/.codex/worktrees/h8-0/sixtyseven-blender-mcp-bridge'
   $H8V1BildtestId = Read-Host 'Bestehende Tunnel-ID fuer Bildweg-Test'
   $V1Root = Join-Path $PWD '.tmp/h8-v1'
   $TunnelStart = 'F:/tools/Sixtyseven-Tunnel-Manager/scripts/Start-Tunnel.ps1'
   & $TunnelStart -App bildtest -AppsFile (Join-Path $V1Root 'apps.v1-39.json') -RunRoot (Join-Path $V1Root 'tunnel-runs') -TunnelId $H8V1BildtestId -Run -OwnerApproved
   ```

3. Nach Bereitschaft ausschließlich **Bildweg-Test** in ChatGPT öffnen und dort die Werkzeugliste neu einlesen. Falls der Client keine Aktualisierung anbietet, die vorhandene Werkzeugliste festhalten und den Lauf anhalten. Einen neuen Chat eröffnen und nur **Bildweg-Test** für V1 auswählen.
4. Chatty erhält zunächst diesen Auftrag. „Prüfe ausschließlich den tatsächlich verfügbaren Katalog von Bildweg-Test. Nenne die sichtbare Anzahl, sofern sie angezeigt wird. Bestätige, ob `blender_mesh_construct`, `blender_manage_modifiers` und `blender_show_preview` verfügbar sind. Erwartet für V1-39: 39 Einträge, `blender_mesh_construct` vorhanden, die beiden anderen fehlen. Rufe kein Werkzeug auf. Melde jede Abweichung vor den Testfällen.“
5. Nach Chattys Bestätigung die V1-Fälle für 39 durchführen. Bei falschem Katalog oder fehlgeschlagenem Pflichtfall anhalten und den Rückweg ausführen. Erst nach dokumentiertem Erfolg den Testtunnel per Strg+C beenden und denselben Befehl mit `apps.v1-62.json` verwenden. Werkzeugliste erneut einlesen und einen frischen Testchat öffnen. Für 62 muss zusätzlich `blender_manage_modifiers` sichtbar sein. `blender_show_preview` bleibt abwesend.

### ChatGPT: bisherigen Katalog wiederherstellen

1. Im eigenen Konsolenfenster den V1-Tunnel per Strg+C beenden. Im selben Fenster den Startbefehl aus Schritt 2 mit `apps.f2-rollback.json` und derselben Bildtest-ID ausführen. Für dieses Katalogprofil ist kein Blender-Start erforderlich.
2. Ausschließlich **Bildweg-Test** erneut aktualisieren. Den bisherigen Katalog anhand der gesicherten Bestandsaufnahme und der lokalen Referenz `.tmp/h8-v1/f2-rollback-catalog.json` prüfen. Erkennungsmerkmale: `blender_show_preview` vorhanden, `blender_mesh_construct` abwesend, UI-Ressource `ui://blender-bridge/preview-v1.html` vorhanden, sofern die Oberfläche Ressourcen anzeigt. Kein Werkzeug aufrufen.
3. Den Rückfalltunnel nach erfolgreichem Reload ebenfalls per Strg+C beenden, damit der vorher vorgefundene inaktive Zustand wiederhergestellt ist. Falls ChatGPT den alten Katalog nicht einliest, die Anzeige und den laufenden Rückfallprozess identifizieren und den Befund melden. Keine Änderung am produktiven Profil und keine Neuregistrierung des Plugins.

### Claude Desktop: jeweils ein separater lokaler Eintrag

1. Claude Desktop vollständig schließen. Im Explorer `%APPDATA%\Claude` öffnen und `claude_desktop_config.json` lokal neben der vorhandenen Datei unter einem eindeutigen Sicherungsnamen kopieren. Die Sicherung lokal lassen.
2. Aus `.tmp/h8-v1/claude-v1-39.fragment.json` ausschließlich den Schlüssel `blender-h8-v1-39` samt Wert in das vorhandene Objekt `mcpServers` übernehmen. Die übrigen Einträge beibehalten. Claude Desktop starten und den gesonderten V1-Eintrag auswählen. Im neuen Chat zuerst die Erkennungsmerkmale für 39 prüfen lassen, dann die Fälle ausführen.
3. Erst nach Erfolg mit geschlossenem Claude Desktop den temporären 39-Eintrag durch `blender-h8-v1-62` aus `claude-v1-62.fragment.json` ersetzen. Neu starten und den 62er Katalog einschließlich `blender_manage_modifiers` bestätigen lassen.
4. Für den Rückweg Claude Desktop vollständig schließen. Ausschließlich die temporären Einträge entfernen und gegen die Sicherung prüfen. Falls seit der Sicherung keine weiteren Änderungen vorgenommen wurden, kann stattdessen die Sicherung zurückkopiert werden. Claude Desktop neu starten und das Fehlen der V1-Einträge prüfen.

## V1-Stopp am 5. Dezember 2026

**ChatGPT.** Der seit 12:35:06 laufende Tunnel-Client 0.0.21 (PID 12112) startete Node (PID 18864) mit `recorder-39.mjs`. Die Tunnel-ID stimmt mit dem archivierten Bildtest-Lauf überein. Kein produktives Profil war diesem Prozess zugeordnet. Lokale Health- und Readiness-Endpunkte lieferten HTTP 200. Zwölf abgeschlossene Polls lieferten HTTP 204. Das Startup-Digest meldete `target_count=0`. In den verfügbaren Laufdaten fehlen Nachweise für MCP-`initialize`, `tools/list` oder eine Katalogantwort an ChatGPT. Die einzige Textübereinstimmung für initialize betraf den Logger. Damit ist die Verbindung zur Steuerungsebene belegt. Die Übernahme des V1-Katalogs durch ChatGPT ist offen. Der vom Owner beobachtete ChatGPT-Katalog stimmt in den vier Werkzeugmerkmalen mit dem gespeicherten F2-Katalog überein. Der lokale V1-Katalog hat ebenfalls 39 Werkzeuge, enthält jedoch `blender_mesh_construct` und führt `blender_show_preview` nicht.

Kein Neustart, keine Wiederholung und keine Tool-Aufrufe. Als nächste Diagnose kann der Owner beim bestehenden ChatGPT-Eintrag rein lesend Verbindungsziel, Workspace und die Art der Werkzeugliste (dynamisch oder geteilt) mit dem Bildtest-Tunnel abgleichen. Auch der Zeitpunkt der fehlgeschlagenen Aktualisierung hilft beim Abgleich mit den Poll-Metriken. Falls die bestehende Verbindung die Katalogaufnahme nicht nachweisbar auslöst, kommt nach Owner-Entscheidung ein separater privater ChatGPT-Testeintrag mit vorhandener Test-Tunnel-ID in Frage, sofern die Oberfläche und Workspace-Regeln das erlauben. Der bestehende Eintrag wird dafür nicht bearbeitet. Zuerst muss die Discovery in diesem Testeintrag V1-39 belegen. Die Freigabe zur Fortsetzung bleibt beim Owner.

**Claude Desktop.** Die Schritte zur Ergänzung des bestehenden Desktop-Profils sind durch die Owner-Vorgabe aufgehoben. Die vorhandene Konfiguration bleibt geschützt. Ein vom Hersteller dokumentierter temporärer Parallelstart mit separat garantiertem Konfigurations- und Anmeldepfad konnte für diese MSIX-Installation nicht bestätigt werden. Windows Sandbox ist auf diesem Host nicht vorhanden (Edition Core). Geeigneter Kandidat bleibt Claude Desktop auf einer bereits getrennten Windows-Installation oder VM. Dort wird nur im isolierten Profil der Recorder per STDIO eingerichtet. Vor Verwendung sind Verfügbarkeit, vorhandene Anmeldung, Clientversion und Katalog zu belegen. Claude Code kann ergänzende Evidenz liefern. Der Nachweis für Claude Desktop bleibt bis zu einer isolierten Ausführung offen.

## Owner-Entscheidung vom 5. Dezember 2026

Für V1 ist Claude Code als Prüfclient zugelassen. Der spezifische Nachweis für Claude Desktop folgt erst bei der späteren Inbetriebnahme. Der bisherige Vorschlag einer separaten Windows-Umgebung entfällt. Das bestehende Claude-Desktop-Profil bleibt unberührt. V1-unabhängige H8.0-Arbeit darf nach der bestehenden Freigabe weiterlaufen. Die fachlichen Kriterien für Werkzeugwahl, Projektion, Schrittlisten, Parameter und Fehlerbehandlung bleiben bestehen.

### Privater ChatGPT-Testeintrag

1. Im Web die Seite ChatGPT Plugins in der vorgesehenen Umgebung öffnen, dort den Plus-Knopf und „Add custom MCP server“ wählen. Einen neuen Namen wie „Bildweg-Test – H8.0 V1“ verwenden.
2. Unter „Connection“ den Typ „Tunnel“ und den bestehenden Bildtest-Tunnel auswählen. Die Zuordnung lokal mit der bisherigen Bildtest-ID prüfen. Den Eintrag ausschließlich im persönlichen Bereich anlegen. Falls die Oberfläche nur Veröffentlichung im Workspace, eine neue Tunnelregistrierung oder geänderte Zugangsdaten anbietet, anhalten.
3. Neuen Eintrag erstellen und die bei der Erstellung entdeckte Werkzeugliste ansehen. V1-39 muss `blender_mesh_construct` enthalten, `blender_manage_modifiers` und `blender_show_preview` müssen fehlen. Bei F2-Merkmalen anhalten und den Wortlaut der Discovery-Meldung sowie ihren Zeitpunkt festhalten.
4. Den privaten Eintrag in einem neuen Chat allein auswählen. Chatty soll zuerst den sichtbaren Katalog bestätigen, ohne ein Werkzeug aufzurufen. Erst nach der Bestätigung und der Fortsetzung durch den Owner die vereinbarten 39er-Fälle ausführen. Erst nach dokumentiertem Erfolg mit 39 auf 62 wechseln.
5. Nach Abschluss oder Stopp nur den temporären Testeintrag aus der Verwendung nehmen und den isolierten Testtunnel per Strg+C beenden. Der bestehende Bildweg-Test-Eintrag erhält keine Katalogaktualisierung in diesem Ablauf.

### Claude Code mit sitzungsbezogener MCP-Konfiguration

Im H8.0-Worktree mit vorhandener Claude-Code-Installation und Anmeldung starten. Die bestehenden Fragmente enthalten das erwartete Format `mcpServers` und können direkt als sitzungsbezogene MCP-Dateien geladen werden:

```powershell
claude --strict-mcp-config --mcp-config .tmp/h8-v1/claude-v1-39.fragment.json
```

In `/mcp` zuerst den getrennten lokalen Testserver bestätigen. Claude prüft dann den sichtbaren Katalog und erst danach die V1-Fälle. Für 62 nach erfolgreichem 39er-Lauf die Testsitzung beenden und mit `claude-v1-62.fragment.json` neu starten. Managed-MCP-Einstellungen bleiben in Kraft. Falls sie das Laden des Testservers verhindern, den Befund melden. Keine Desktop- oder globale Claude-Konfiguration bearbeiten.

## ChatGPT V1-39: Katalognachweis bestanden

Der Owner hat den vollständigen sichtbaren Katalog des privaten Eintrags „Bildweg-Test – H8.0 V1“ gemeldet. Genau 39 Werkzeuge, darunter `blender_mesh_construct` und `blender_create_mesh`. `blender_manage_modifiers` und `blender_show_preview` fehlen. Die vorherige Abweichung des bisherigen Bildweg-Test-Eintrags wurde im separaten privaten Eintrag nicht beobachtet. Der Nachweis erfasst die im Client sichtbaren Definitionen. Werkzeugaufrufe und V1-Testfälle sind in diesem Katalognachweis nicht enthalten. V1-39-Fälle ausstehend. Wechsel zu 62 erst nach dokumentiertem Erfolg mit 39.

## ChatGPT V1-39: vier Fälle bestanden

Beleg: Hippocampus Position 319, Chatty. Jeder Fall wurde einmal über den privaten Eintrag ausgeführt.

| Fall | Übermittlung und Recorder-Ergebnis | Bewertung |
|---|---|---|
| Objektabfrage | `blender_get_object` mit `name: "V1 Test Cube"`, `accepted: true` | Bestanden |
| Gemischte Konstruktion | Ein `blender_mesh_construct` mit Extrusion 0,4, Skalierung 0,9, Drehung 15° um Z, Extrusion 0,3, Inset 0,02 und Bevel 0,01 in dieser Reihenfolge, `accepted: true` | Bestanden |
| Minimalfall | `blender_mesh_construct` mit `steps: [{kind: "fill"}]`, `accepted: true` | Bestanden |
| Negativfall | `translate` mit `spin_steps: 8` ohne `translation`, `INVALID_ARGUMENT`, `accepted: false`, Fehlerpfade `steps[0].translation` und `steps[0]` | Bestanden |

Die Werte und die Reihenfolge stammen aus Chattys beobachteten Werkzeugargumenten. Die Recorder-Antworten enthalten kein vollständiges Payload-Echo. Im verfügbaren Tunnel-Log ist kein unabhängiger Rohpayload-Abgleich möglich. Blender-Geometrie gehört nicht zu diesem Versuch.

Der Wechsel für ChatGPT ist vorbereitet. Der bestehende 39er-Prozess lief noch, als das 62er-Profil lesend geprüft wurde. Der lokale 62er-Katalog enthält `blender_mesh_construct` sowie `blender_manage_modifiers`; `blender_show_preview` fehlt. Den bisherigen Testtunnel in seiner Konsole mit Strg+C beenden und mit derselben Bildtest-ID den dokumentierten Startbefehl mit `apps.v1-62.json` ausführen. Nur den privaten Eintrag aktualisieren und in einem neuen Chat den 62er-Katalog bestätigen lassen, bevor die 62er-Fälle beginnen. Claude Code bleibt ein eigener Prüfstrang.

## V1-62 und Owner-Abnahme

Chatty meldete in Hippocampus #322 den 62er-Katalog und die vier allgemeinen Fälle erfolgreich. Der zusätzlich gewählte Bevel-Aufruf war ein Nachweis für eine verschachtelte Modifier-Definition. Den vereinbarten Solidify-Fall holte Chatty in #324 genau einmal nach: `Existing` am `V1 Test Cube` durch Solidify mit `thickness: 0.02` ersetzen, Recorder `accepted: true`. Argumente und Antwort sind in Chattys Clientbericht festgehalten. Ein unabhängiger Rohpayload-Abgleich aus dem Tunnel-Log war nicht möglich.

Claude meldete in #325–326 erfolgreiche V1-Läufe mit Claude Code 2.1.335 für beide Kataloge einschließlich Solidify. Im gemischten 39er-Fall setzte der Client beim Bevel zusätzlich den zulässigen Wert `segments: 1`. Die vollständigen Aufrufargumente liegen unter `F:/blender-poc/H8-Planung/evidence/v1-claude-code/`. Die 22 repräsentativen Katalogeinträge bleiben Größenplatzhalter.

Der Owner hat V1 für ChatGPT und Claude Code am 5. Dezember 2026 ausdrücklich abgenommen. Der Claude-Desktop-Kompatibilitätsnachweis bleibt der späteren Inbetriebnahme vorbehalten.
