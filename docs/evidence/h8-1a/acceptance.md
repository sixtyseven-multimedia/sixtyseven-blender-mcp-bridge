# H8.1a Abnahmeakte

Kandidat auf `codex/h8-1a`, Referenz `aca3810`. Diese Prüfung betrifft den lokalen Worktree.

## Bestandene Prüfungen

- unit · 101 bestanden, 1 übersprungen, 0 fehlgeschlagen
- contract · 137 bestanden, 0 übersprungen, 0 fehlgeschlagen
- integration · 52 bestanden, 0 übersprungen, 0 fehlgeschlagen
- T08 (STDIO, 32 MiB) sah den Kindprozess im Gesamtlauf nach der 5-s-Wartefrist noch als laufend. Im gezielten Wiederholungslauf bestand T08 mit derselben Frist. Testzahlen enthalten das Wiederholungsergebnis.

- ESLint, TypeScript (Server und Widget), Build und 83/83 Python-Unittests bestanden.
- Blender 5.3.0 · 11/11 Hintergrund-Suites einschließlich 62/62 Measure-Vektoren und Geometrie-Checks bestanden.
- Lokaler STDIO → Bridge → Blender-Lauf mit flüchtigem Loopback-Port. Measure lieferte einen gültigen Messwert und drei erwartete Einzelfehler. Analyze Geometry lieferte die erwarteten Befunde ohne Funde am Standardwürfel. Je Aufruf genau ein erfolgreicher Audit-Eintrag.
- Die Vertragstests prüfen, dass ungültige Eingaben Blender nicht erreichen. Measure und Analyze Geometry können strukturierte Hinweise zurückgeben. Die anderen Werkzeuge behalten ihre SDK-Fehlerantworten.
- Katalog 43/42 Werkzeuge, 88496/83749 Byte. Gegenüber aca3810 kommt Measure hinzu. Bei Analyze Geometry ändern sich Werkzeugtext und das optionale checks-Schema. Die übrigen Einträge sind bytegleich. Die Reihenfolge einiger JSON-Schlüssel in den beiden Geometrieschemas kann sich durch die SDK-Publikation ändern. S2-Pins und Widget-Baseline bestanden.
- Die frühere [Mutationsprüfung](measure-mutants.json) erkannte alle elf Mutanten. [Einzelnetz und Reinheit](measure-budget.json), [Katalog](catalog-checks.json).

## Offene Abnahme

1. Undo-Stack-Länge. Im Hintergrund war Undo vor und nach den Aufrufen nicht verfügbar. Der Nachweis der Länge steht aus.
2. Laufzeit großer Mesh-Paare. [Die Probe mit 2 × 250.000 Quads](measure-large-pair.json) verfehlt das 10-s-Ziel. Distance brauchte 43,080 s, Intersects 42,995 s, jeweils bis BUDGET_EXCEEDED. Einzelfall je Abfragetyp, getrennt vom erfolgreichen Einzelnetz (Median 6,198 s, Maximum 7,960 s). Keine Aussage zur Leistung anderer Paare.
3. Claude prüft die Nacharbeiten am finalen lokalen Stand. Chattys Aufgabe T1 steht nach einer freigegebenen Installation an.
4. André entscheidet über die Skill-Entwürfe sowie separat über Merge und Inbetriebnahme. Für diesen Lauf gab es keine Veröffentlichung oder Installation.
