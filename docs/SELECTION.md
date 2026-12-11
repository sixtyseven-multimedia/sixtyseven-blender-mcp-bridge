# Auswahl und Tags

`blender_select_elements` liest Vertices, Kanten oder Flächen des Basismeshes. Es ändert weder die sichtbare Auswahl noch den Modus. Das Feld `selection` bestimmt Domäne, Koordinatenrahmen und Kriterien. `combine` bildet Schnittmenge (`all`) oder Vereinigung (`any`). `grow` erweitert die Menge über die Nachbarschaft und `invert` kehrt sie anschließend um. `offset` und `limit` begrenzen die ausgegebenen Indizes, während `count` die vollständige Menge zählt.

- Für waagerechte Oberseiten normal zur Z-Achse kombiniere `direction` mit einem `extreme`-Kriterium in derselben Domäne.
- Für senkrechte Kanten verwende `direction` in der Kantendomäne und kontrolliere das Ergebnis mit Bounds und Komponenten.
- Für offene Ränder verwende `boundary` in der Kantendomäne. Für den Umriss einer auf diese Weise identifizierten Flächenregion verwende `rim` mit einem passenden Flächenkriterium. Eine geschlossene Bohrungswand hat keine topologisch offenen Kanten.
- Wähle `object` für objektbezogene Geometrie und `world` für eine Szeneachse. Beachte ausgemeldete Einschränkungen bei nicht einheitlicher Skalierung. Verwende `expected_count` vor Schreibaufrufen zur Kontrolle des Arbeitsbereichs.

Bei `indices` gehört `mesh_revision` zum Kriterium. Eine Deckelung in der Antwort macht nur die Indexausgabe kürzer. Wiederhole die Abfrage mit der nächsten Seite, wenn du mehr Indizes brauchst.

`blender_tag_elements` schreibt Boolesche Attribute mit `tag_action` `set`, `add` oder `remove`. Es braucht aktuelle Mesh- und Tag-Revisionen sowie die Bridge-Sitzung und eine Operations-ID. Bei Weltraumauswahl ist die Objekt-Revision erforderlich. Bei Revisionskonflikten lies Geometrie, Tags und Auswahl neu.

Die Ressourcengrenze liegt bei 400.000 Vertices, Kanten, Flächen und Ecken zusammen. Die kooperative Zeitgrenze beträgt neun Sekunden. Messungen stehen in [budgets.json](evidence/h8-full/budgets.json). Die Auswahlerweiterung für `blender_edit_mesh` ist in [BLOCKERS.md](evidence/h8-full/BLOCKERS.md) dokumentiert.
