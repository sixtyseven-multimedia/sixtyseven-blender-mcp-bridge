# H10 · Lokalisierte Materialknoten #638

Basis 4c7d90f, isolierte Tests mit Blender 5.3.0 am 12.12.2026.

Die Bibliothek adressiert intern erzeugte Oberflächenänderungen und die
Zielknoten der mitgelieferten Vorlagen über den Knotentyp. Mehrdeutige
implizite Ziele führen zu einem Fehler. Explizite Graphoperationen behalten
ihre Namen. Für reine Einstellungen dient der aktive Materialausgang als
Ziel der leeren Knotenänderung. Neutrale Lichtmessung und Lichtformer
ermitteln den Principled-Shader ebenfalls anhand seines Typs.

Neue Bibliotheksmaterialien verwenden für ihre beiden Standardknoten
portable Namen, sofern die Definition keinen lokalen Standardnamen vorgibt.
Bestehende Knoten werden nicht umbenannt. Beim Export werden nicht in ASCII
darstellbare Standardnamen in der Definition auf portable Namen abgebildet,
wenn Typ und aktuelle Übersetzung übereinstimmen und der Name frei ist.
Auch übersetzte ASCII-Standardnamen wie Material-Ausgabe erhalten im
Export portable Adressen. Die Quellrevision bleibt auf den Originalgraphen bezogen. Fremdsprachige
Namen außerhalb der aktiven Übersetzung, Namenskollisionen und freie
Unicode-Namen bleiben den bisherigen Grenzen des Graphformats unterworfen.
Die Validierungsregeln des Protokolls bleiben unverändert.

## Prüfergebnisse

- localized_materials_test.py bestand für en_US, de_DE, fr_FR, es und ja_JP
  mit aktivierter Übersetzung neuer Datennamen. Alle 15 Vorlagen wurden je
  Sprache validiert. Geprüft wurden native Materialien, metal_polished,
  reine Einstellungen, Export und erneuter Aufbau mit Revisionsvergleich,
  Wechsel der Sprache, explizite Namen samt Typkollision, neutrale
  Messung, gobo_flag und softbox_panel.
- Derselbe Test auf 4c7d90f scheiterte beim Aktualisieren eines Materials
  mit einem Wertknoten namens Principled BSDF und umbenanntem Shader.
- h9_library_test.py, h9_graph_patch_test.py und set_world_test.py bestanden.
  13 Graph- und 14 Materialtests in Python bestanden.
- Die Suche nach festen Anzeigenamen im Add-on und den Vorlagen erfasste
  auch vier Principled-Ziele im Archetypenkatalog. Freie Graphadressen,
  Socket-IDs und Brücken-eigene Sammlungsnamen bleiben unverändert.

Der gemeinsame Rollout enthält auch #633. set_world lehnt indirekte,
stummgeschaltete und fehlende Hintergründe sowie verknüpfte angeforderte
Eingänge ab, bevor es Werte ändert. Das gilt auch für Reroute und Mix.

## Nachprüfung #640

Auf 46f9d21 erzeugte das Update eines nativen deutschen Zielmaterials
aus einem englischen Export einen zweiten Ausgang. Beim Aktualisieren werden
wiederverwendbare Standarddeklarationen aus dem Export auf die eindeutigen
typgleichen Standardknoten der aktiven Sprache abgebildet. Bei unklarer
Zuordnung wird die Änderung vor dem Schreiben abgelehnt. Alte deutsche
Exporte mit Entfernung des nicht vorhandenen englischen Ausgangs werden
bei vorhandenem deutschem Ausgang berücksichtigt.

Der Regressionstest prüft Updates auf fünf Quellmaterialien und alle 25
Sprachpaare mit einem zweiten vorhandenen Ziel. Namen, Knotenidentitäten,
Anzahl, Verbindung und geänderte Rauheit werden geprüft. Hinzu kommen ein
älterer deutscher Export sowie ein mehrdeutiger französischer Graph, dessen
Revision nach der Ablehnung unverändert bleiben muss.
