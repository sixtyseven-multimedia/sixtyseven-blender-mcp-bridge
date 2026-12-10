# Modellieren mit H8

## Varianten und Revisionen

`blender_mesh_deform` führt bis zu 16 Positionsänderungen auf einer getrennten Mesh-Kopie aus und veröffentlicht zusammen mit `changes` ein neues Objekt. Ein Fehler verwirft den gesamten Aufruf. Mit `retire_source` wird die Quelle nach erfolgreicher Veröffentlichung in Viewport und Render verborgen. Mesh- und Objekt-Revisionen sichern jeweils unterschiedliche Teile des Auftrags. Weltoperationen und tagbasierte Auswahl brauchen die passende zusätzliche Revision.

Eine spätere Deformationsstufe kann mit dem Kriterium `role` und `role: "affected"` die tatsächlich bewegten Vertices einer früheren Stufe desselben Aufrufs auswählen. `falloff` wirkt nur innerhalb der Auswahl. Die Blender-Proben prüfen die Topologie, unveränderte Vertices und den Erhalt der getesteten UVs, Farbwerte, Tags und Materialslots.

`blender_apply_transform` erzeugt eine Variante eines lokalen Einbenutzer-Meshes ohne Modifier. `origin_mode` unterstützt `keep`, `bounds_center` und einen expliziten Weltpunkt (`point`). Die Quelle und ihre Kinder bleiben an ihrer Weltposition. Eingebackene Spiegelung kehrt die Flächenorientierung um. Delta-Transforms und Nicht-Objekt-Parenting liegen außerhalb der Implementierung.

## Modifier, Körper und Organisation

- `blender_get_object` kann mit `modifiers: "summary"` oder `"full"` den Stack samt unterstützten Details lesen. Unbekannte Typen erscheinen als `supported: false`.
- `blender_add_modifier` akzeptiert `weighted_normal`. Im Hartflächenfall verändert der Modifier die Corner-Normalen bei gleichen Vertex- und Flächenzahlen. Sharp-Kanten und Bevel sind Teil des Workflows. Blender hat seit 4.1 keinen früheren Auto-Smooth-Schalter mehr.
- `blender_boolean` nutzt standardmäßig `EXACT`. `FLOAT` und `MANIFOLD` sind explizite Optionen. Prüfe bei `FLOAT` koplanare Fälle und verwende bei Geometriefehlern einen anderen Solver.
- `blender_create_solid` baut Extrusions-, Rotations- und Rundboxkörper. `blender_create_sweep` transportiert ein Profil entlang eines Pfads. Für Kurven sind einzelne unmodifizierte POLY- und BEZIER-Splines geprüft. Das erweiterte Loft bietet optionale Ausrichtung, Resampling, Interpolation und Caps.
- `blender_organize_objects` bearbeitet pro Aufruf eine Aktion. Join prüft Mesh-Revisionen und die unterstützten Datenlagen vor Veröffentlichung. Beim Parenting bleibt die Weltlage erhalten.

Die [Messdaten](evidence/h8-full/budgets.json) und der [Anforderungsabgleich](evidence/h8-full/REQUIREMENTS.md) beschreiben den belegten Umfang. Prüfe den Werkzeugkatalog deiner Bridge-Sitzung.
