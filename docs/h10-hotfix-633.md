# H10 · set_world #633 und Sprachprüfung

Blender 5.3.0, 12.12.2026, separate Werksszenen mit deaktivierter
Skriptausführung. Basis ist 76fca3a. Keine Tests an der produktiven Szene.

## Änderung und Gegenprobe

set_world folgt dem Surface-Eingang des für die Renderengine aktiven
Weltausgangs. Nur ein direkt angeschlossener, nicht stummgeschalteter
ShaderNodeBackground wird beschrieben. Bei fehlendem oder indirektem
Hintergrund sowie verlinktem angefordertem Eingang erhält der Aufrufer
VALIDATION_ERROR vor dem Ändern der Farbe oder Stärke. Eine verlinkte
Farbe erlaubt weiterhin das Ändern der freien Stärke.

Auf 76fca3a scheiterte die Gegenprobe am unveränderten Farbeingang von
„Hintergrund“. Mit dem Patch bestand blender_tests/set_world_test.py in
de_DE mit Übersetzung (EEVEE), de_DE ohne Übersetzung (Cycles) und en_US
mit Übersetzung (EEVEE). Geprüft wurden auch fehlende Welt, umbenannter
aktiver Knoten, unverbundener Namenszwilling, Stärke null, getrennte
Änderungen und Ablehnung ohne Teiländerung.

## Weitere Befunde außerhalb dieses Fixes

Suche im Add-on nach festen Knotennamen, Zugriffen auf Datenblöcke und
generierten Graphoperationen. Gezielte Proben mit übersetzten neuen
Datennamen, keine vollständige Prüfung aller Sprachen und Graphen.

| Probe | en_US | de_DE | fr_FR, es, ja_JP |
|---|---|---|---|
| metal_polished instanziieren | OK | OK | Principled BSDF fehlt |
| Export erneut instanziieren | OK | Material Output fehlt | durch ersten Fehler blockiert |
| Definition nur mit Einstellungen validieren | OK | Knoten fehlt | Knoten fehlt |
| preview_stats.neutral | OK | OK | AttributeError |
| manage_lighting shaper_create mit gobo_flag | OK | OK | AttributeError |

- operations/material_library.py verwendet Material Output als Ersatzoperation
  bei leeren Graphen und nimmt beim Export englische Standardnamen an.
  Auf Deutsch heißt der Knoten Material-Ausgabe.
- material_definition.py setzt Principled BSDF in erzeugten Operationen voraus.
  operations/preview_stats.py und operations/h10.py suchen denselben Namen
  direkt. Französische, spanische und japanische Werksszenen übersetzen ihn.
- operations/atmosphere.py erzeugt den Hintergrund über den Typ. Die Zeichenfolge
  Background dient dort der Typbildung und ist kein Zugriff per Anzeigename.

Für spätere Korrekturen die Standardknoten anhand ihres Typs ermitteln und
explizite Namen aus Benutzergraphen unverändert lassen.
