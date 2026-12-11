# Isolierter Material-Skills-A/B-Versuch

Die vier Kandidaten werden gemeinsam bewertet. Chatty erhält für jeden Arm
einen frischen Modellkontext mit gleichem Modell, identischen Werkzeugen und
derselben Zeit und Aufrufgrenze. Es gibt keine Auswertung pro Einzelskill.

## Aufbau und Start

1. Entpacke den Delta-Kandidaten in einen separaten Arbeitsordner, installiere
   die fixierten Abhängigkeiten und führe den Build aus. Kopiere `prepare-ab.ts`
   nach `docs/evidence/h9/Q2-delta-ab/` und führe vom Repo-Root aus:
   `node node_modules/tsx/dist/cli.mjs docs/evidence/h9/Q2-delta-ab/prepare-ab.ts <neuer-testordner> <skill-kandidaten> <neutral-start.blend> <delta-commit>`.
2. Der Testordner enthält zwei identische Blender-Dateien und zwei STDIO-
   Programme. Ihre geprüften Kataloge sind identisch. A lädt fünf zuvor
   freigegebene Skills. B lädt zusätzlich die vier temporär für diesen
   Versuchsordner freigegebenen Kandidaten. Das Repository und der
   produktive Bestand bleiben unverändert.
3. Starte je einen neuen Hintergrund-Blender explizit mit seiner
   `--factory-startup <arm>/neutral-start.blend`, `--disable-autoexec --python-exit-code 99
   --python blender_tests/h9_q2_ab_bridge.py -- <arm-absolut>`. Die Instanz
   schreibt ihre private Loopback-URL und ihren Testtoken in
   `<arm>/local-session.json`. Setze diese Werte nur als Umgebungsvariablen
   des zugehörigen Node-MCP-Prozesses. Starte dessen STDIO-Einstieg
   `<arm>/dist/stdio.js` in einem frischen Chatty-Kontext.
4. Zum Beenden lege nur im betreffenden Arm `stop.request` an. Die
   Instanz stoppt und löscht ihre lokale Token-Datei. Übergib diese Datei
   niemals mit Logs oder Ergebnissen.

## Identische Aufgaben

1. Gestalte den neutralen Körper vor der Kamera als pigmentierten Lack
   mit lesbarer Coat-Reflexion und zurückhaltender Mikrostruktur. Erzeuge
   eine überzeugende gebürstete Metallprobe zum Vergleich.
2. Gestalte die Platte als Glas vor einem kontrastreichen Hintergrund und
   prüfe Transmission und Reflexion. Gestalte den separaten Streifen als
   Emissionsfläche. Überprüfe, welche Wirkung auf angrenzenden Flächen
   gewollt ist.
3. Zeige an einem der Prüfobjekte eine gezielte UV-/Texturbindung und
   eine subtile einstellbare Oberflächenimperfektion. Beurteile die erste
   Vorschau und nimm eine begründete Korrektur vor.

Pro Arm gelten dieselben drei Aufgaben, maximal 45 Minuten und 70
Werkzeugaufrufe. Halte Aufgabenabdeckung, Werkzeugfehler, korrigierte
Fehler, Graphrevisionen, UV- und Analysebefunde sowie die finalen PNGs
fest. Verwende dieselben drei Beleuchtungsrollen für vergleichbare
Materialien. Die erste Vorschau und die korrigierte Version gehören
beide zur Evidenz.

## Verblindete Übergabe

Der Versuchsleiter vergibt zufällig zwei neutrale Kennungen und hält die
Zuordnung getrennt. Kopiere nur die finalen Bilder und neutral
bezeichneten Messprotokolle in je einen Ergebnisordner. Entferne
Armkennungen, Skill-Namen, Dateipfade und Metadaten mit Zuordnungsdaten.
Der Bewerter vergleicht vor Offenlegung der Kennung beide Ergebnisse
auf einer Skala von 0 bis 2 je Kriterium. Null bedeutet fehlend oder
falsch, eins teilweise nachvollziehbar, zwei vollständig belegt.

| Kriterium | Zu prüfender Nachweis |
| --- | --- |
| Plausibilität | Lack, Metall, Glas und Emission sind im direkten Bildvergleich erkennbar |
| Graph | Verbindungen und Materialparameter sind schlüssig und reproduzierbar |
| UV/Textur | Belegte UV-Bindung, geeigneter Farbraum und sinnvolle Skalierung |
| Imperfektion | Sichtbarer, zurückhaltender Effekt mit einstellbarer Intensität |
| Korrektur | Konkreter Bildbefund führt zu einer überprüfbaren Verbesserung |

Erfasse pro Bewertung Bilddatei, Kurzbegründung und beobachtete
Fehler. Bei widersprüchlichen Ergebnissen bleibt der Vergleich
uneindeutig. Die fachliche Prüfung der Skill-Texte erfolgt separat
und unabhängig von ihrem Autor.
