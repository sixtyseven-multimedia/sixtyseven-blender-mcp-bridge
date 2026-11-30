# F1 – Visueller Rückkanal: Abnahmebericht

Stand: 30.11.2026. Implementierung: Codex. Basis: `fb679968bee04e595ada60b7a66d9dd01584ae68`. Branch: `feature/visual-return-channel`, Arbeitskopie ausschließlich `F:\blender-poc\bridge-visual-return-channel`.

**Die Funktion ist implementiert; eine vollständig grüne F1-Gesamtprüfung liegt wegen Umgebungsblockaden nicht vor.** Die fokussierten neuen Prüfungen bestehen. Claude übernimmt anschließend das unabhängige Änderungsreview; dieses ist noch nicht erfolgt. Menschliche Abnahme und Veröffentlichung sind nicht erfolgt. F2–F4 wurden nicht begonnen.

## Implementiert

- `blender_show_preview`, standardmäßig aus, mit Prozess-Einstellung `BLENDER_PREVIEW_UI=on|off`, festen Startverweigerungen und erlaubter Herkunftsprotokollierung.
- Gemeinsamer neutraler Render-Kern; getrennte native/interaktive Ausgabe. Das bestehende Renderwerkzeug behält Bildblock und historische Doppelung kleiner Bilder.
- Effektiver Katalog bei jedem Aufruf, gemeinsam für Registrierung und Startvalidierung; unabhängige Referenzen, Vergleich über echte STDIO-Prozesse, Namensidentität und Duplikatprüfung vor Maps.
- Versionierte UI-Ressource, strenge CSP, ausschließlich `_meta` für Bilddaten. Zahlen, UUID, MIME, Signatur, kanonisches Base64 und Bytezahl geprüft; freie Bridge-Texte, Kameranamen und Fehlerdetails verworfen.
- Englische UI mit AppBridge-Handschlag, PNG/JPEG, Hashprüfung, getrennten Instanzen und explizitem Klick. Teilzustand „hochgeladen, nicht übergeben“, Wiederverwendung derselben Datei-ID, Wiederherstellung lesbaren Widget-Zustands und Warnung bei unklarem vorherigem Upload. Keine automatische Übertragung oder Wiederholung.
- Typprüfung des Browsercodes, reproduzierbarer UI-Bau, dokumentierte Einrichtung und gebündelte Lizenztexte. Die bestehende CI baut bereits vor den Tests; daran war keine weitere Änderung nötig.

## Tatsächliche Abhängigkeiten

| Änderung | Ergebnis |
|---|---|
| Neue direkte Entwicklungsabhängigkeit | `@modelcontextprotocol/ext-apps` exakt `1.7.5` |
| Neue transitive Abhängigkeit | `@standard-schema/spec` exakt `1.1.0` |
| esbuild nun direkt als Entwicklungsabhängigkeit | `0.28.1` → exakt `0.28.2` |
| 26 optionale `@esbuild/*`-Plattformpakete | jeweils `0.28.1` → `0.28.2` |
| Sonstige Paketversionen / entfernte Pakete | keine |
| SDK / zod | unverändert `1.32.2` / `4.6.7` |

Der vollständige semantische Unterschied steht in [lockfile-diff.json](evidence/f1/lockfile-diff.json): **2 zusätzliche Pakete, 27 Versionsänderungen, keine Entfernung**, Root- und zugehörige Auflösungs-/Integritätsmetadaten. React/React DOM wurden nicht installiert.

Der Registryzugriff scheiterte an `ENOTFOUND`; der erste Offline-Resolverversuch hatte keinen Cacheeintrag. Die freigegebenen Versionen und deren Lockfile-Metadaten wurden daraufhin aus dem vorhandenen Prototypbestand übernommen, bestehende Basispakete in die eigene Arbeitskopie kopiert und anschließend `npm install --offline --ignore-scripts --no-audit --no-fund --cache .npm-cache` erfolgreich ausgeführt („up to date“). Dies ist **kein frischer Download-/Tarball-Integritätsnachweis und kein sauberer `npm ci`-Nachweis**. Keine zusätzliche Abhängigkeit wurde eingeführt. Belege: [Installation](evidence/f1/install-offline.txt), [Paketbestand](evidence/f1/dependencies.txt).

## Q1–Q10

| ID | Ergebnis | Beleg / Grenze |
|---|---|---|
| Q1 | bestanden | Katalog `off/on`, vollständiges initialize einschließlich erneutem initialize, Ressourceninhalt/CSP und unbekannte URI; ungültige Einstellung/fehlendes Bündel vor stdout; gezielte Inventar-Gegenproben und dynamische Duplikatprüfung |
| Q2 | bestanden mit Testdouble | SDK und echter STDIO-Prozess: Erfolg, SDK-Eingabefehlerform, Bridge-Fehler, Timeout, Abbruch ohne Wiederholung; Fetch wird im Kindprozess ausdrücklich durch einen Testpreloader ersetzt, keine Socket-Verbindung |
| Q3 | bestanden mit Testdouble | Marker in Kameraname, Warnung, Fehlertext und Details nicht in sichtbarer Antwort oder stderr; gezielte Durchreichungs-Gegenprobe |
| Q4 | bestanden mit Testdouble | PNG/JPEG-Signaturen, ungültiges Base64, falsche Länge/MIME, beschädigte Daten und 2-MiB-Payload über echtes STDIO. Vollständige Bilddekodierung bewusst nur im Browser |
| Q5 | bestanden | Ein lokaler automatisierter Edge-Lauf: tatsächliche PNG/JPEG-Anzeige/Übergabe, Doppelklick, zwei Instanzen, fehlende Funktion, Uploadfehler, keine CSP-/Skriptfehler in den Erfolgsfällen |
| Q6 | bestanden | Erfolgreicher Upload, gescheiterte Zustandsübergabe, neue UI-Instanz mit wiederhergestelltem Zustand; Wiederholung mit derselben Datei-ID ohne Zweitupload. Gegenprobe erkennt falsche Erfolgsmeldung |
| Q7 | bestanden | Hashabweichung sperrt die Übergabe; gezielte Variante ohne Sperre wird erkannt |
| Q8 | **teilweise bestanden, Gesamtregression blockiert** | Build, Lint und Typprüfungen grün. `npm run check` scheitert am regulären Vitest-Konfigurationsloader (`EPERM`, realpath). Unterstützter nativer Loader: 56 Tests bestanden, 12 vorhandene Token-Datei-Fälle an gesperrtem realpath blockiert, 1 übersprungen. Python: 64/66 bestanden; 2 vorhandene Socketfälle durch WinError 10013 blockiert. Übrige socketabhängige Integration nicht erneut gestartet, da die Verbindungsblockade direkt nachgewiesen war |
| Q9 | bestanden mit Testdouble | Native Ausgabe bei `off/on` für kleine und große Bilder einschließlich Metadaten, Warnungen und historischer Doppelung unverändert gegenüber den aus dem Ausgangscode abgeleiteten Erwartungen |
| Q10 | Quellgleichheit belegt; Rohbytevergleich eingeschränkt | 32 versionierte Add-on-Dateien und Bridge-Client ohne Git-Diff zum Ausgangscommit, LF-normalisierte SHA-256 gleich. Bei 10 Add-on-Dateien unterscheiden sich die rohen Checkout-Bytes ausschließlich durch CRLF/LF gegenüber der Konsolidierungsarbeitskopie. **Keine rohe Bytegleichheit zwischen diesen Arbeitskopien behauptet; keine Add-on-Datei zur Normalisierung geändert** |

Die neuen Unit-/STDIO-Prüfungen bestehen **11/11**, der lokale Browserlauf **9/9**, darunter genau die zwei vereinbarten Q6/Q7-Gegenproben. Das ist keine zusätzliche Mutationsserie. Belege: [neue Prüfungen](evidence/f1/focused-tests.json), [Browser](evidence/f1/browser.json), [reguläre Unit-Fälle mit nativem Loader](evidence/f1/unit-and-preview.json), [check](evidence/f1/check.txt), [Python](evidence/f1/python.txt), [Integrität und wiederholter UI-Bau](evidence/f1/integrity.json). Lint und Typprüfung stehen in den gleichnamigen Textdateien im Nachweisordner.

Alle Läufe erfolgten unter Windows. Der Browserprüfstand verwendet den vorhandenen Prototypansatz mit offizieller AppBridge, hier aus einer lokalen Datei ohne HTTP/CDP und ohne zusätzliche Pakete. Neuladen ist lokal durch eine neue UI-Instanz mit dem gespeicherten Zustand nachgebildet. Reales ChatGPT-Neuladen gehört zu F2. Erste lokale Fehlläufe wurden nach konkreter Ursache korrigiert: ungültige Fähigkeits-Testdaten und ein UI-Textkriterium, das versehentlich auch den versteckten Testskripttext las. Sie werden nicht als Produktfehler oder erkannte Gegenprobe gezählt.

## Lizenzbestand

Tatsächlich im Browserbündel enthalten: `@modelcontextprotocol/ext-apps 1.7.5`, `@modelcontextprotocol/sdk 1.32.2`, `zod 4.6.7`, `zod-to-json-schema 3.25.2` (ISC). Inventar: [components.json](../ui/preview/components.json). Die vollständigen Originaltexte liegen in `ui/preview/licenses/` und werden mit `THIRD_PARTY_NOTICES.txt` nach `dist/ui/` ausgeliefert. Jede ausgelieferte HTML-Ressource enthält sie zusätzlich als inertes JSON. Der Build vergleicht die tatsächlichen Bundler-Eingänge und Versionen mit dem Inventar. Die Lizenzkopien wurden byteweise gegen die Auslieferung geprüft.

esbuild und @standard-schema/spec sind Build-/Typabhängigkeiten und nicht im Browserbündel enthalten. Die ext-apps-Lizenz enthält den ursprünglichen MIT/Apache-2.0-Übergangshinweis und die Lizenztexte. Eine juristische Bewertung einzelner Beiträge oder eine Veröffentlichungsfreigabe wird nicht behauptet. Die Veröffentlichungsvoraussetzungen aus A5 bleiben bestehen.

## Eigene Schlussprüfung und Claudes Review

Die eigene Prüfung fand keinen verbleibenden konkreten Produktcodefehler im geänderten Umfang. Die Umgebungsblockaden bleiben offen; sie wurden weder durch gelockerte Produktionsprüfungen noch durch als echte Netzwerkbelege ausgegebene Mocks verdeckt. Add-on und Bridge-Client wurden nicht bearbeitet. Konsolidierungs-HEAD und dessen Status sind unverändert (`fb679968…`, lediglich das bereits vorhandene unversionierte `diagnostics/`). Keine laufenden Dienste, Tunnelkonfigurationen oder Plugins verändert; keine Live-Tests, Pushes, Merges oder Veröffentlichung.

**Verfahrensabweichung:** Die `on`-Referenz entstand nach den ersten beiden unregistrierten Dateientwürfen, statt streng vor dem ersten Entwurf des neuen Werkzeugs. Sie wurde unabhängig aus dem Vertrag geschrieben und importiert keinen Prüfling; die Basisreferenz entstand vor allen Quelländerungen. Siehe die explizite Provenienz in `tests/fixtures/preview/README.md`. Claude soll insbesondere diese Referenz unabhängig mit dem Vertrag abgleichen.

Für Claudes fokussiertes Review:

1. Diff ausschließlich von `fb679968…` bis zum Feature-Endstand; insbesondere neutraler Render-Kern und unveränderte native Ausgabe.
2. `preview-ui.ts`: erlaubte Felder, Fehlerabschluss, MIME/Base64/Größenprüfung und keine freien Bridge-Texte; SDK-Eingabeprüfung bleibt A2.
3. `effectiveTools`, Startprüfung und Referenzen: kein zwischengespeicherter Basiskatalog, Identität nach Namen, Duplikate vor Maps und unabhängiger Soll-Katalog.
4. `widget.ts`: Klickgrenze, angezeigte/hochgeladene Bytes, Teilzustand, gleiche Datei-ID, Synchronität/Readback von widgetState und Verhalten bei fehlender Speicherung.
5. Lizenzinventar gegen esbuild-Metadaten und Auslieferung; Q8-Blockaden, Q10-Zeilenenden und Referenzprovenienz nicht als vollständig grüne Nachweise behandeln.

Keine vollständige Testwiederholung für das Review vorgesehen. Die noch fehlende Gesamtregression benötigt später einen unterstützten DEV-Prüfweg mit funktionierendem Testloader, realpath und Loopback. H7 fehlt auf dieser Basis weiterhin und wird gemäß A3 spätestens bei F3 gegen seinen dokumentierten Ausgangsbefund geprüft. Maximale reale Uploadgrößen, weitere Clients und tatsächliche Bildwahrnehmung bleiben F2/F4 bzw. ausdrücklich ungeprüft.

## Lokale Commits und Stopp

| Commit | Inhalt |
|---|---|
| `78051da` | Basis-/Vertragsreferenzen und Freigabevorlage |
| `054def5` | Implementierung, Paketänderungen, gezielte Prüfungen, UI und Lizenzen |
| Abschließender Dokumentationscommit | Dieser Bericht und Prüfnachweise; Hash im abschließenden Git-Protokoll |

Claudes fachlicher Diff ist `git diff fb679968bee04e595ada60b7a66d9dd01584ae68..054def5`; der nachfolgende Commit enthält nur den Bericht und Nachweise. Nichts wurde gepusht oder zusammengeführt. **Stopp zur Abnahme; kein Übergang zu F2–F4.**

## Nachtrag: Korrekturen B-1 bis B-3 (30.11.2026)

Vom Owner nach Hippocampus-Nachricht 140 ausdrücklich freigegeben. Ausgang: `9a3861c41663cb71bbea5750d956559a251dcc40`. Geprüfter neuer Produkt-/Test-Endstand: **`adfb7121e5cf6e7c82ef6e68698f1502ee204528`**. Der anschließende Nachweiscommit ergänzt ausschließlich diesen Bericht und die Ergebnisdateien.

- **B-1:** 25 feste englische Fehlertexte, je Code verschieden; Unbekanntes bleibt `INTERNAL_ERROR`. Unabhängige Erwartungstabelle und `on.json` wurden manuell vor dem Produktcode geschrieben und in **`948a754bd30091b1dc981b0babb30de524b38fb7`** separat committet. Node diente nur zur SHA-256-Berechnung, kein Schema-Export wurde verwendet. `off.json` bleibt unverändert. Ein zusätzlicher Unit-Fall prüft sämtliche Zuordnungen gegen die eigene Tabelle und unbekannte Codes; A2 bleibt unverändert.
- **B-2:** Ein erkannter Bildkonflikt ist für die Instanz endgültig. Ladeabschluss, Wiederherstellung, Globals-Ereignis und Uploadabschluss können die Sperre nicht aufheben. Nach einem Konflikt wird kein Upload neu gestartet und kein Bild ans Modell angehängt. Eine bereits im Upload befindliche Datei-ID darf privat erhalten bleiben. Nachweis: zwei gezielte Browserfälle für Konflikte während Laden bzw. Upload.
- **B-3:** Vorhandene, unbrauchbare private Zustände sowie gescheiterte Lesezugriffe führen zu `unknown` mit Doppelupload-Hinweis. Ohne gespeicherten Stand/Sitzungsmerker bleibt es `ready`; kein stiller Upload. Ein neuer Browserfall prüft fehlende/falsch typisierte/ungültige IDs, fehlenden oder fremden Hash, falsche private Form und einen werfenden Getter; zusätzlich den leeren Ausgangszustand.

**Prüfungen auf dem unveränderten Commit:** Build, Lint und Typprüfung bestanden; fokussierte Tests **12/12** (vorher 11); lokaler Browserlauf **12/12** (vorher 9), einmal ausgeführt. Keine Wiederholungen, keine zusätzliche Mutations-/Last-/Auditserie. Nachweise mit vollständigem Prüfcommit: [Laufmanifest](evidence/f1-corrections/run.json), [fokussierte Tests](evidence/f1-corrections/focused-tests.json), [Browserfälle](evidence/f1-corrections/browser.json); die Textprotokolle enthalten ebenfalls den Prüfcommit. Der beigefügte Runner ist die verwendete Prüf-Orchestrierung, kein Referenzgenerator.

Neuer HTML-SHA-256: `b5e97787cf310d04f1044e9bba53daa18dd1fcd62a59ee2d1f31af2f6cb0e7b7`. Der bisherige Bündel-Vergleichswert gilt für diesen Stand nicht mehr. Fachlicher Korrektur-Diff: `git diff 9a3861c41663cb71bbea5750d956559a251dcc40..adfb7121e5cf6e7c82ef6e68698f1502ee204528` (11 Referenz-, Produkt- und Testdateien). Produktiv geändert wurden nur `preview-ui.ts` und `widget.ts`.

**Nachgetragenes V-2:** Im ursprünglichen F1 wurde das Lint-Skript von `eslint src tests scripts/*.ts vitest.config.ts` auf `eslint src "tests/**/*.ts" scripts/*.ts vitest.config.ts` geändert und im damaligen Bericht nicht ausdrücklich genannt. JavaScript-/MJS-Testdateien werden dadurch nicht von ESLint erfasst; Syntax/Bündelung und Browserausführung sind gesonderte Nachweise. Das Skript wurde in diesem Korrekturauftrag nicht verändert.

Abhängigkeiten, Lockfile, nativer Renderpfad, Blender-Add-on, Bridge-Client, Konsolidierungszweig und laufende Dienste blieben unverändert. Kein `npm ci`, kein vollständiger `npm run check`, keine Live-Tests, Pushes, Merges oder Löschungen. **Q8 bleibt offen; dieser Nachtrag ist keine F1-Abnahme.** Claude prüft anschließend nur den Korrektur-Diff und aktualisiert den ergänzenden Prüfauftrag; dessen Durchführung bleibt gesondert freizugeben. Stopp nach Rückmeldung im Hippocampus.
