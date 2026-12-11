# H8-Abnahmeakte

**Abnahmestand `6ecd59a` und Nacharbeiten zu #494 auf `codex/h8-full`.** Der lokale Referenztag `h8-1a-ref` zeigt auf `9a40ef57e45601922c1a17654a58335abb3c4777`. Die [Anforderungstabelle](REQUIREMENTS.md) führt jeden Nachweis und die offenen Punkte. Claude hat `6ecd59a` unabhängig geprüft und mit Auflagen abgenommen (#494).

## Stand je Phase

| Phase | Ergebnis |
| --- | --- |
| P0 | Referenztag und eigenständiger Git-Worktree geprüft. |
| P1 | Auswahl, Revisionen, Varianten, Journal, Änderungsquittungen, Wiederholung und Rollen mit Blender-Proben belegt. Lokales Gate `h8-p1-ok`. |
| P2 | Auswahl und Tags geprüft. `edit_mesh.criteria` ist nach #493 begründet geparkt. Mit `select_elements` die passenden Basismesh-Indizes ermitteln, für dieselbe Geometrie `get_mesh.revision` als `expected_revision` lesen und die Indizes an `edit_mesh` mit `selection.mode: "indices"` übergeben. Rollen sind in unterstützten Modellieraufrufen verfügbar. `edit_mesh` selbst akzeptiert `all` und `indices`. |
| P3 | Add-Modifier-Pflichtumfang, Stack-Ausgabe und -Verwaltung, Apply Transform, Mesh-Fase, Boolean-Solverwahl und begrenzte Modifier-Auswertung nachgewiesen. Lokales Gate `h8-p3-ok`. |
| P4 | 13 Konstruktions-, 11 Deformations- und 16 Cleanup-Varianten geprüft. Lokales Gate `h8-p4-ok`. |
| P5 | Solid, Sweep und Loft lokal geprüft. Tag `h8-p5-ok`. |
| P6 | Organisation und Join lokal geprüft. Tag `h8-p6-ok`. |
| P7 | Optionale `section`- und `contacts`-Abfragen zurückgestellt. Das durchgängige Gate für P1–P6 ist wegen P2 offen. |
| P8 | Windows-Regression, Doku, fünf Werkzeug-abgeglichene Skill-Entwürfe und beidseitige Versionsprobe. Der Linux-Toleranzvergleich steht aus. |

[Entscheidungen](DECISIONS.md), [Blocker](BLOCKERS.md), [Arbeitsprotokoll](LEDGER.md) und [Skill-Freigabeliste](SKILLS-RELEASE.md) ergänzen die Akte.

## Testmatrix

| Prüfung | Ergebnis |
| --- | --- |
| ESLint, TypeScript einschließlich UI | Windows, beide TypeScript-Profile und ESLint bestanden. |
| TypeScript-Unit-, Integrations- und Vertragsprüfung | 290 bestanden, 1 übersprungen (POSIX-Dateirechte unter Windows). Darin 109 Prüfungen der Vertragsmechanik. |
| Python | 84 bestanden. |
| Blender-Suites | 24 von 24 im Standardrunner bestanden, darunter alle 13 H8-Suites. |
| Zusätzliche H8-Proben | Drei Jukebox-Läufe und beide Versionsrichtungen bestanden. Die P1-Mutantenprobe läuft separat. |
| Versionswechsel | H8.1a-Server ↔ H8-Add-on und H8-Server ↔ H8.1a-Add-on über STDIO und authentifiziertes HTTP geprüft. Neue Auswahloperation wird im alten Teil erwartungsgemäß abgelehnt. Status und bestehender Objektaufruf funktionieren weiter. |
| Linux und Director-Praxis | Linux-/POSIX-Toleranzvergleich auf diesem Rechner nicht ausgeführt. WSL ist nicht installiert. Acht Director-Praxisläufe stehen nach der späteren Installation an. |

## Nachprüfung zu #494

Im Nachlauf bestanden ESLint, beide TypeScript-Profile, 153 Vitest-Tests aus Unit und Integration sowie 84 Python-Tests. Der POSIX-Test wurde unter Windows übersprungen. Der Timeout des Abgleichs der freigegebenen Skill-Pakete beträgt 30 Sekunden. Alle fünf Entwurfsdigests wurden gegen die lokalen Dateien geprüft.

## Mutantenprobe

Im Worktree `.tmp` anlegen und `python3 blender_tests/h8_core_mutants.py <Blender-Pfad>` separat ausführen. Im Lauf zu #494 wurden alle drei P1-Mutanten erkannt.

## Direkter Katalogvergleich

| Startmodus | Werkzeuge H8.1a → H8 | Bytegleiche Bestandswerkzeuge | H8-Kataloggröße |
| --- | ---: | ---: | ---: |
| Preview an | 43 → 54 | 39 | 178.013 Bytes |
| Preview aus | 42 → 53 | 38 | 173.266 Bytes |

Die vier geänderten Bestandsverträge enthalten die erlaubten Erweiterungen bei `get_object`, `add_modifier`, `boolean` und `loft_profiles`. Der [Direktvergleich](reference-diff.json) enthält die Felddeltas und die SHA-256-Werte beider Varianten. Die [Kataloghistorie](catalog-size.json) enthält die Messwerte je Änderung. Der gemessene Katalog liegt unter dem begründet angepassten Richtwert von 180.000 Bytes. Das größte neue Schema bleibt unter 14.000 Bytes.

## Messungen und bekannte Grenzen

| Probe | Ergebnis |
| --- | --- |
| Netzauswahl | 388.081 Elemente in 1,876 s. Probe mit 424.121 Elementen vorab abgelehnt. |
| Array-Auswertung | 82.944 Flächen in 0,508 s. Schätzung mit 414.720 Elementen vor Aktivierung abgelehnt. |
| Mesh-Fase | 1.920 Kanten → 4.160 Flächen in 0,228 s. Probe mit 3.600 Kanten vor Wirkung abgelehnt. |
| Jukebox-Kopie | Deformation 597 Vertices, Konstruktion 5 zusätzliche Flächen, Cleanup 760 Shading-Änderungen. Siehe Einzelmessungen. |

[Budgets](budgets.json), [Deformation](deform-jukebox.json), [Konstruktion](construct-jukebox.json), [Cleanup](cleanup-jukebox.json) und [Layer-Matrix Konstruktion](construct-attributes.json) sowie [Layer-Matrix Cleanup](cleanup-attributes.json).

Die Referenz und die lokale Kopie haben SHA-256 `f39b85b7bf7ace1b157f797713ff6db3ede015e419cbd32d9863a4816481d862`. Die Jukebox-Quellgeometrie behielt ihre Mesh-Revision.

- Stackverwaltung lehnt fremde oder nicht zuverlässig rekonstruierbare Modifier ab, darunter Custom-Bevel-Stacks. Die separate Mesh-Fase unterstützt Custom Profile. Der Boolean-Modifier kann gesetzt und gelesen werden. Seine Auswertung mit externem Operand liegt außerhalb der gemeinsamen Auswertungs-Positivliste.
- Cleanup trennt vollständige zusammenhängende Komponenten. Die Quellobjekte und -meshes bleiben erhalten. Potenziell verlustbehaftete Schritte verlangen `allow_data_loss`.
- Kurven-Sweeps verwenden einzelne unmodifizierte POLY- oder BEZIER-Splines. Join akzeptiert die geprüften Material- und UV-Lagen. Der Float-Boolean kann bei koplanaren Eingaben ein ungültiges Resultat liefern, das verworfen wird.
- H8.1a-Grenzen zu Undo, Paarbudgets, transversalen Schnittprüfungen und Dickenstichproben bleiben in der [H8.1a-Akte](../h8-1a/acceptance.md) dokumentiert.

## Lokale Änderungshistorie

| Commit | Inhalt |
| --- | --- |
| `bab5a72` | Auswahl- und Transaktionskern |
| `7b1745b`, `4746e34` | Auswählen und Taggen |
| `8038693`, `1c6419b`, `8e2abc5` | Loft, Solid und Sweep |
| `383c9d4` | Organisation und Collections |
| `d2cef47`, `bea7485`, `ce85da8`, `fec406e` | Modifier-Ausgabe, Boolean-Solver, Weighted Normal und Apply Transform |
| `b95f1c0`, `d09d44a`, `28b774f`, `a20004a` | Weitere Modifier, Stackverwaltung und Mesh-Fase |
| `61c7d69`, `ca678e2`, `d33f5de`, `ee32181` | Mesh-Familie und wiederholbare Operationsbindung |
| `f7ea62b` | Kompatibilitätsprüfung und lokale Dokumentationsentwürfe |

Die [Regressionsdaten](regression.json) halten die Testergebnisse für diesen Stand fest.
