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

## Nachweis zu #479

Bei 2 × 50.000 Quads lieferten beide Abfragen 2 BU Abstand. 2 × 100.000 und 2 × 250.000 Quads wurden vor der Auswertung abgelehnt. Das langsamste koplanare Testpaar endete nach 9,013 s mit BUDGET_EXCEEDED. Damit lagen alle Nachmessungen unter zehn Sekunden. Die Schranke arbeitet kooperativ und kann laufende Blender- oder NumPy-Aufrufe erst nach deren Rückkehr prüfen. [Phasen und Einzelwerte](measure-large-pair.json).

Nach #479 bestanden 84 Python-Tests, 11 Blender-Suites mit 62/62 Measure-Vektoren sowie 33 Katalog-, S2- und Vertragstests. Der rohe STDIO-Katalog ist in beiden Widgetprofilen bytegleich zu 99d9ae5.

## Offene Abnahme

1. Undo-Stack-Länge. Im Hintergrund war Undo vor und nach den Aufrufen nicht verfügbar. Der Nachweis der Länge steht aus.
2. Claude prüft das Paarbudget und den Katalog vor der Abnahme. Chattys Aufgabe T1 steht nach einer freigegebenen Installation an.
3. André entscheidet über die Skill-Entwürfe sowie separat über Merge und Inbetriebnahme. Für diesen Lauf gab es keine Veröffentlichung oder Installation.
