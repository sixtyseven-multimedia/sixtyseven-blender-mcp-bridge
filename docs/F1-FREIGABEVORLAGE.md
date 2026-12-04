# F1-Freigabevorlage – Visueller Rückkanal

Stand: 30.11.2026. Ursprüngliche Freigabevorlage; F1 anschließend vom Owner freigegeben, einschließlich lokaler Commits und benannter Abhängigkeiten. Der Abnahmebericht beschreibt den tatsächlichen Abschlussstand.

## Grundlage und Isolation

Verbindlich: `F:\blender-poc\audit\Konsolidierung\Integrationsplan-visueller-Rueckkanal-verbindlich-2026-11-30.md`, insbesondere Abschnitte 2–6, 8 und Abweichungen A1–A5. SHA-256: `03c564e951ec327f943d76d6a3efe4b3142b628f0de4167622b54f28957e50fb`.

Phase 4 ist laut Owner abgeschlossen und abgenommen. Ausgangscommit: `fb679968bee04e595ada60b7a66d9dd01584ae68`.

Branch `feature/visual-return-channel` und eigene Git-Arbeitskopie `F:\blender-poc\bridge-visual-return-channel` sind auf diesem Commit angelegt. Der Konsolidierungszweig `integration/stdio` und seine Arbeitsdateien bleiben unverändert; dort bereits vorhandenes unversioniertes `diagnostics/` bleibt unangetastet. Git-Verwaltungsdaten für den neuen Worktree wurden angelegt. Keine Zugangsdaten oder lokalen Umgebungsdateien werden übernommen.

## Zur Freigabe: Umsetzung F1

1. Vor der ersten Codeänderung Basisaufzeichnung über einen lokalen STDIO-Prozess gegen eine Fake-Bridge, ohne Blender-/Tunnelkontakt; unabhängige Referenzen für `off/on` lesen und mit Prüfsumme festhalten. Neuen Werkzeugeintrag vor seiner Implementierung aus dem Vertrag schreiben.
2. Gemeinsamen neutralen Render-Kern, getrennte native/interaktive Ausgabe und effektiven Katalog gemäß K1–K9 umsetzen. `BLENDER_PREVIEW_UI` bleibt standardmäßig `off`.
3. Server, Ressource, Oberfläche, Zustände, Build und Dokumentation gemäß verbindlichem Vertrag umsetzen; bestehendes Renderverhalten erhalten.
4. Q1–Q10 ausführen, Lizenzbestand samt erforderlichen Texten für die Auslieferung erstellen, fokussiertes Änderungsreview und Ergebnisbericht vorlegen.

Ausführender: Codex mit eigener abschließender Prüfung. Gemäß F1-Freigabe übernimmt Claude anschließend das fokussierte unabhängige Änderungsreview anhand von Diff und Prüfnachweisen, ohne vollständige Testwiederholung.

## Benannte Abhängigkeiten und vorgesehener Lockfile-Unterschied

Statisch aus dem Ausgangs-Lockfile und dem vorhandenen Prototyp-Lockfile ermittelt; kein Resolverlauf, keine Installation und noch kein geändertes Lockfile.

| Paket | Änderung |
|---|---|
| `@modelcontextprotocol/ext-apps` | neu als direkte Entwicklungsabhängigkeit, exakt `1.7.5` |
| `esbuild` | direkte Entwicklungsabhängigkeit, exakt `0.28.2`; vorhandenen transitiven Eintrag `0.28.1` auf `0.28.2` anheben |
| `@standard-schema/spec` | neu transitiv über ext-apps, im Lockfile exakt `1.1.0` |
| `@esbuild/*` | 26 vorhandene optionale Plattformpakete von `0.28.1` auf exakt `0.28.2` |
| `@modelcontextprotocol/sdk`, `zod` | bestehende Lockfile-Versionen `1.32.2` und `4.6.7` beibehalten |

Die 26 Plattformpakete sind: `aix-ppc64`, `android-arm`, `android-arm64`, `android-x64`, `darwin-arm64`, `darwin-x64`, `freebsd-arm64`, `freebsd-x64`, `linux-arm`, `linux-arm64`, `linux-ia32`, `linux-loong64`, `linux-mips64el`, `linux-ppc64`, `linux-riscv64`, `linux-s390x`, `linux-x64`, `netbsd-arm64`, `netbsd-x64`, `openbsd-arm64`, `openbsd-x64`, `openharmony-arm64`, `sunos-x64`, `win32-arm64`, `win32-ia32`, `win32-x64`, jeweils unter `@esbuild/`. Auf Windows x64 wird das passende Binärpaket verwendet; die anderen Einträge sichern die plattformübergreifende Auflösung, unter anderem für die bestehende CI.

`tsx` verlangt `esbuild ~0.28.0`; die geplante Version erfüllt diese Vorgabe, ein zweiter esbuild-Baum ist nicht erforderlich. React und React DOM sind optionale Peers von ext-apps und werden nicht installiert. Keine zusätzliche Browser-Testbibliothek vorgesehen; der vorhandene Prototyp-Testaufbau wird wiederverwendet.

Erwartete Lockfile-Änderung: zwei zusätzliche Pakete, 27 Versionsänderungen (esbuild plus Plattformpakete), Root-Entwicklungsabhängigkeiten und zugehörige Auflösungs-/Integritäts- und Abhängigkeitsmetadaten. Keine weiteren Paketversionen ändern. Der tatsächlich erzeugte Unterschied wird vor dem Paketdownload kontrolliert; zusätzliche Pakete oder abweichende Versionen erfordern eine Umfangsklärung. Die vorhandenen Prototyp-Metadaten sind der Versionsnachweis; der Prototyp-Lockfile wird nicht vollständig übernommen.

## Vereinbarte Prüfungen Q1–Q10

| ID | Übernommener Umfang |
|---|---|
| Q1 | Effektiver Katalog, Ressourcen und Fähigkeiten `off/on` über echten STDIO-Prozess gegen unabhängige Referenzen; gezielte Fälle fehlend, zusätzlich, doppelt, Schema/Annotation/UI-Metadaten verändert |
| Q2 | SDK/STDIO: Erfolg, ungültige Eingabe, Bridge-Fehler, Timeout, Abbruch |
| Q3 | Marker in Warnung, Fehlermeldung, Details und Kameraname; keine Offenlegung über content, structuredContent oder stderr; gezielte Durchreichungs-Gegenprobe |
| Q4 | PNG, JPEG, beschädigte Bilddaten, Antwort nahe 2 MiB |
| Q5 | Ein automatisierter lokaler Browserlauf: Anzeige, Übergabe, zwei Instanzen, fehlende Funktion, Upload-Fehler |
| Q6 | Upload erfolgreich, Zustandsübergabe fehlgeschlagen, Neuladen; gezielte Gegenprobe für Zweitupload/falsche Erfolgsmeldung |
| Q7 | Hash-Abweichung sperrt Übergabe; gezielte Gegenprobe ohne Sperre |
| Q8 | Build und `npm run check`; vorhandene Konfigurations-, Logger-, Lebenszyklus- und Abbruchtests verwenden/gezielt ergänzen |
| Q9 | Natives `blender_render_preview` bei `off/on` gegenüber der maßgeblichen Basis unverändert |
| Q10 | `blender_addon/` prüfsummengleich |

Windows ist maßgeblich. H7 liegt noch nicht im Ausgangszweig: gemäß A3 spätestens bei F3 den dokumentierten Ausgangsbefund für `off` vergleichen; erwartete rote Zeilen nicht als neue Fehler werten. Keine zusätzlichen umfangreichen Audit-, Last- oder Mutationsserien und keine zusätzliche Browsermatrix. Q1–Q10 sind jetzt nicht ausgeführt.

## Grenzen, Stopp und Abnahme

F1 umfasst nach Freigabe die benannten Paketänderungen, lokale Umsetzung, lokale Prüfungen, Lizenzbestand und fokussiertes Review. Keine Änderungen am Blender-Add-on, `src/bridge/client.ts`, Konsolidierungszweig oder laufenden Diensten. Keine Live-Tests, Tunnel-/Plugin-Umschaltung oder Veröffentlichung. F2–F4 bleiben gesondert. Commits und Pushes sind nicht enthalten.

Bei zusätzlicher Abhängigkeit, Umfangsänderung oder Add-on-Bedarf anhalten. Abschluss mit konkretem Diff, Q1–Q10-Ergebnissen, Lizenzbestand, Reviewbefunden und offenen Punkten zur Abnahme; keine automatische Zusammenführung. Zusammenführung erst nach Phase 8 und eigener F3-Freigabe.

**Freigabeentscheidung:** F1 einschließlich der oben benannten Abhängigkeiten und Lockfile-Änderungen freigeben; ohne Commits, Pushes und Live-Tests.
