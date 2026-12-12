# H10 · Materialvorschau #624

Prüfprotokoll vom 12.12.2026 für den lokalen Patch auf Basis von `bc94eea`.
Die Ergebnisse stammen aus der Fehlerbehebung vor dem Commit. Die unabhängige
QS und der produktive Betriebsnachweis sind eigene Schritte.

## Reproduktion und Ergebnis

Blender 5.3.0 im Hintergrund mit Werkseinstellungen und deaktivierter
Skriptausführung. Nur das Material `R67 Lacquered Cherry Wood` aus
`RocknRolla67_H10_Kirschholz_V3_Innenraum.blend` wurde in die Testinstanz geladen.
Die Vorschau verwendete `curved_panel`, `studio_neutral`, 256 × 256 Pixel,
8 Samples und PNG. Die laufende Szene blieb unberührt.

| Sprache | Neue Datennamen übersetzen | Basis | Patch |
|---|---|---|---|
| de_DE | an | VALIDATION_ERROR für Background | PNG erfolgreich |
| de_DE | aus | PNG erfolgreich | PNG erfolgreich |
| en_US | an | PNG erfolgreich | PNG erfolgreich |

Alle drei Varianten ergaben nach der Korrektur dieselben mittleren RGB-Werte
(0,381540 / 0,357288 / 0,344695). Der Vergleich der Szenen- und
Datenblockübersicht vor und nach jedem Aufruf war unauffällig.

Die temporäre Vorschauwelt erhält je nach Sprache einen anders benannten
Hintergrund. Die Verknüpfung verwendet jetzt den Namen des Knotens vom Typ
`ShaderNodeBackground`. Der Regressionstest `assert_localized_background`
in `blender_tests/h9_material_preview_test.py` prüft die Verbindung vom
Verlauf zum Farbeingang von „Hintergrund“ und das Aufräumen der Testwelt.

## Vorhandene Prüfergebnisse

- 40/40 Blender-Laufzeitsuiten bestanden. Nach Ergänzung eines fehlenden
  Testordners in der isolierten Kopie wurde ab der Unterbrechung fortgesetzt.
- 121 Python-Tests bestanden nach Wiederholung mit Zugriff auf das Temp-Verzeichnis.
- Vitest ohne temporäre Testkopie ergab 151 bestanden, 3 Zeitüberschreitungen
  und 1 übersprungenen Test. Die drei betroffenen Dateien aus beiden Läufen
  (preview-ui, skills-stdio, skill-package) bestanden anschließend mit einem
  Worker alle 35 Tests. Diese Wiederholungen zählen nicht zusätzlich.
- Lint, TypeScript, Katalogprüfung und git diff --check bestanden.
