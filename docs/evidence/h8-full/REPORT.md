# H8-Abnahmeakte

**Stand nach `fec406e` und dem lokalen Dokumentations- und Kompatibilitätslauf.** Der Branch `codex/h8-full` basiert auf dem lokalen Tag `h8-1a-ref` bei `9a40ef57e45601922c1a17654a58335abb3c4777`. P5 und P6 haben lokale Gates. Das Gesamtgate ist offen.

## Abgleich und offene Abnahme

| Phase | Ergebnis |
| --- | --- |
| P0 | Referenztag und eigenständiger Git-Worktree geprüft. |
| P1 | Auswahl, Revisionen und Journal sind umgesetzt und in den ausgelieferten Pfaden erprobt. Die vollständige Rollen- und Attributabnahme hängt von den offenen P4-Werkzeugen ab. |
| P2 | `select_elements` und `tag_elements` geprüft. Die additive `edit_mesh.criteria`-Erweiterung ist wegen des S2-Konflikts zurückgestellt. Frage an Claude in Hippocampus #485. |
| P3 | Modifier-Ausgabe, Weighted Normal, Boolean-Solverwahl und Apply Transform geprüft. Weitere Add-Modifier-Varianten und -Felder, Stackverwaltung, Mesh-Fase und die dazugehörigen Auswertungs- und Budgetnachweise sind offen. |
| P4 | Elf Deformationsvarianten geprüft. `mesh_construct` und `mesh_cleanup` sowie deren Attribut-, Rollback- und Jukebox-Nachweise sind offen. |
| P5 | Solid, Sweep und Loft lokal geprüft. Tag `h8-p5-ok`. |
| P6 | Organisation und Join lokal geprüft. Tag `h8-p6-ok`. |
| P7 | Die optionalen Abfragen `section` und `contacts` hängen am offenen Gate für P1–P6. |
| P8 | Windows-Regression, Zuordnung der Anforderungen, Doku, fünf Werkzeug-abgeglichene Skill-Entwürfe und beidseitige Versionsprobe liegen vor. Linux-Toleranzvergleich, vollständiger Abgleich der offenen Werkzeuge und unabhängige Abnahme durch Claude stehen aus. |

Der [vollständige Anforderungsabgleich](REQUIREMENTS.md), [Entscheidungen](DECISIONS.md), [Blocker](BLOCKERS.md) und das [Arbeitsprotokoll](LEDGER.md) gehören zur Akte. Die [Skill-Freigabeliste](SKILLS-RELEASE.md) enthält Entwurfsdigests und die späteren Praxisläufe.

## Testmatrix für den belegten Stand

| Prüfung | Ergebnis |
| --- | --- |
| ESLint, TypeScript einschließlich UI | Bestanden unter Windows. |
| TypeScript-Unit-, Integrations- und Vertragsprüfung | 290 bestanden, 1 übersprungen (POSIX-Dateirechte unter Windows). Darin 109 Prüfungen der Vertragsmechanik. |
| Python | 84 bestanden. |
| Blender 5.3.0 im Hintergrund | 11 von 11 Standardsuites. Ergänzend Auswahl, Varianten, Tags, Loft, Körper, Sweep, Organisation, Modifier und Deformation analytisch und gezielt geprüft. |
| H8.1a-Server ↔ H8-Add-on und H8-Server ↔ H8.1a-Add-on | Beide Kombinationen lokal über STDIO und authentifiziertes HTTP geprüft. Neue Auswahloperation wird im alten Teil erwartungsgemäß abgelehnt. Status und bestehender Objektaufruf funktionieren weiter. |
| Linux-CI und acht Director-Praxisläufe | Ausstehend. Die Praxisläufe setzen die spätere Installation voraus. |

Die TS-Gesamtprüfung schloss nach Korrektur der unabhängigen Add-Modifier-Referenz und der Werkzeugzähler grün ab. Die POSIX-Prüfung zählt nicht als bestanden. Die Standardsuites werden mit eigenen Blender-Benutzerpfaden gestartet. Alle Modellproben verwenden temporäre Objekte für Rollback und Messung.

## Katalog und Messungen

`tools/list` enthält 50 Werkzeuge mit Preview (133.188 Bytes) und 49 ohne Preview (128.441 Bytes). Die [Kataloghistorie](catalog-size.json) enthält die SHA-256-Werte beider Varianten und die Messwerte je aufgenommener Änderung. Nach Abzug der jeweils erlaubten Erweiterung stimmten die alten Katalogbytes. Der Netzauswahl-Probelauf mit 388.081 Elementen dauerte 1,876 s. Belegte Budgets und Vorab-Ablehnungen stehen in [budgets.json](budgets.json). Die Jukebox-Deformation bewegte in 0,791 s 597 von 15.657 Vertices bei 18.950 Flächen. [Messrohdaten](deform-jukebox.json).

Die Referenz und die lokale Jukebox-Kopie haben SHA-256 `f39b85b7bf7ace1b157f797713ff6db3ede015e419cbd32d9863a4816481d862`. Die geprüfte Quellgeometrie der Kopie behielt ihre Mesh-Revision.

## Lokale Änderungshistorie

| Commit | Inhalt |
| --- | --- |
| `bab5a72` | Auswahl- und Transaktionskern |
| `7b1745b`, `4746e34` | Auswählen und Taggen |
| `8038693`, `1c6419b`, `8e2abc5` | Loft, Solid und Sweep |
| `383c9d4` | Objekte und Collections |
| `d2cef47`, `bea7485`, `ce85da8`, `fec406e` | Modifier-Ausgabe, Boolean-Solver, Weighted Normal und Apply Transform |
| `61c7d69` | Mesh-Deformation |

Lokale Tags im Auftrag sind `h8-1a-ref`, `h8-p5-ok` und `h8-p6-ok`. Für die übrigen Phasen liegt kein lokaler Gate-Tag vor.
