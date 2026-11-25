# Blender Formwerkzeuge PoC 02a – Splines & Surfaces

Status: experimentelles Änderungspaket, **noch nicht in echtem Blender abgenommen**. Grundlage: bridge (2).zip (23 Werkzeuge). 29 Werkzeuge nach Integration. Keine neuen Abhängigkeiten. Keine Änderung am Bildrückkanal. Keine Änderung an Toolbox oder bestehenden .blend-Dateien.

## Umfang
- create_curve/get_curve/edit_curve: jeweils ein natives 3D-Spline-Objekt (Bezier AUTO, Poly, NURBS), 2–128 Punkte, Radius, Tilt, NURBS-Gewicht. Edit ersetzt die vollständige Definition in einer neuen Variante. Keine expliziten Bézier-Handles oder Mehrfachsplines in dieser Stufe.
- sweep_profile: nativer runder Bevel-Sweep, Punkt-Radien, minimale Verdrehung, optionale Kappen; keine frei geformten Sweep-Profile. Quellkurve bleibt erhalten.
- loft_profiles: lineare Quad-Verbindung expliziter gleich langer 3D-Punktreihen, optional geschlossener Umfang, offene Enden. Keine automatische Punktkorrespondenz, keine NURBS-Flächeninterpolation.
- convert_to_mesh: neue Mesh-Variante eines begrenzten gesweepten Kurvenobjekts. Keine beliebige Modifier-Auswertung.
- get_status: zusätzlich tatsächliche geladene Operationsliste.
- Nicht enthalten: Boolean, allgemeines evaluate_mesh/analyze_geometry, Selbstschnittprüfung, frei definierte Sweep-Profile.

## Installation (erst nach Sicherung und Prüfung)
1. Genesis unter eigenem Namen sichern, wenn menschlich freigegeben; niemals Erstwerk überschreiben. Blender und Node-Server beenden. Repository und installiertes Add-on sichern. ZIP enthält nur Änderungen relativ zum Repository. Vor dem Überschreiben die Baseline-Hashes aus BASELINE.sha256 prüfen, sofern Dateien seit Upload verändert wurden. ZIP ins Repository F:\blender-poc\bridge entpacken.
2. Im Repository `npm run build`, `npm test`, `npm run test:integration`, `node scripts/test_curve_mcp.mjs`. Das vorhandene Node-Setup weiterverwenden; keine Neuinstallation erforderlich.
3. Echter Blender-Test isoliert, nicht in der aktiven Szene:
```powershell
& "F:\portable_software\Blender\5.3.0\blender.exe" --background --factory-startup --python-exit-code 1 --python "F:\blender-poc\bridge\scripts\test_curve_runtime.py"
```
Bei einem Fehler nicht installieren; vollständige Ausgabe prüfen.
4. Erst nach bestandenen Tests die Add-on-Dateien aus dem Repository tatsächlich in die portable Installation übernehmen:
```powershell
Copy-Item -Path "F:\blender-poc\bridge\blender_addon\blender_chatgpt_bridge\*" -Destination "F:\portable_software\Blender\5.3.0\portable\scripts\addons\blender_chatgpt_bridge" -Recurse -Force
```
5. Blender wie bisher mit OpenGL starten. In Blender-Python-Konsole lesend: `from blender_chatgpt_bridge.dispatcher import OPERATIONS; print(len(OPERATIONS), sorted(OPERATIONS))`. Erwartet: 29. Node-Server starten, ChatGPT-Plugin aktualisieren und falls nötig neu verbinden. Live get_status muss loaded_operations mit 29 Einträgen liefern. Danach Live-Read, Create, Edit, Sweep, Loft, Convert und Preview überprüfen.

## Teststand
- TypeScript-Build mit den im Upload enthaltenen JS-Abhängigkeiten: PASS.
- Python unittest: 18 Tests (14 bestehende + 4 neue), PASS; darin 13 negative neue Subtests.
- In-memory MCP SDK: 29 Tools, 6 korrekte Weiterleitungen, 10 negative Fälle vor Bridge-Aufruf, beide Bildkanäle mit Testdaten: PASS.
- Python compileall: PASS.
- Vollständige Vitest-Suite in diesem Linux-Container nicht ausgeführt: Upload enthält Windows-native Pakete; offline npm ci scheitert an fehlenden Lockfile-Einträgen. Lockfile nicht verändert.
- Echter Blender-Runtime-Test mitgeliefert, hier nicht ausführbar (kein Blender/bpy installiert). Kein Live-Nachweis, keine Freigabe.

## Perspektivwechsel / Review
Als unabhängiger Prüfer: erfolgreiche Registrierung ist kein Beweis der Laufzeit; Test im echten Blender und anschließende Installed-Operations-Prüfung sind zwingend. Revisionen schützen definierte Spline-Daten und Transformationen, nicht alle externen Szenenzustände oder Materialien. Varianten sind keine vollständigen Kopien von Animationen/Constraints/Parenting. Konvertierung und Loft prüfen die bestehende Mesh-Validierung, aber nicht Selbstüberschneidungen oder geometrische Güte. Die native Bevel-Auswertung kann versionsabhängige Ergebnisse liefern; insbesondere Kappen, zyklische Kurven und NURBS benötigen zusätzliche Runtime-Gegenproben. Paket bleibt experimentell.

Referenzen: Blender 5.3 Python API Curve und Spline; Sverchok Zero-Twist Frame und Surface from Curves (Loft). Keine Fremdimplementierung übernommen.
