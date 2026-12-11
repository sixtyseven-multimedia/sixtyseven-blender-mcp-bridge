# Measure

`blender_measure` führt bis zu 16 Abfragen in einem lesenden Batch aus. Unterstützt sind `bounds`, `element_stats`, `raycast`, `closest_point`, `distance` und `intersects`. Ergebnisse verwenden Blender-Welteinheiten. `unit_scale` gibt den Umrechnungsfaktor der Szene an. Jede Abfrage liefert einen eigenen Ergebnis- oder Fehlereintrag.

## Ressourcenbudgets

[limits.json](../contract/limits.json) dokumentiert die Laufzeitkonfiguration. Der BVH-Pfad prüft pro Objekt 250.000 Flächen und höchstens 500.000 Dreiecke. Für einen Batch gelten zusätzlich kumulierte Quell- und Snapshot-Grenzen von 2.097.152 Vertices, 6.291.456 Kanten, 2.097.152 Flächen und 8.388.608 Ecken. Für Paarabfragen mit zwei Netzobjekten gelten zusammen 100.000 Flächen, 200.000 Dreiecke und je 400.000 Vertices und Kanten. Quellnetze werden vor der Auswertung und Snapshots vor dem Kopieren geprüft. Paarabfragen teilen sich pro Batch 8.000.000 Arbeitseinheiten und neun Sekunden aktive Paarzeit. Die monotone Frist wird beim Aufbau und während der Kandidaten- und Geometrieprüfung geprüft. Einzelne Blender- oder NumPy-Aufrufe bleiben während ihrer Ausführung ununterbrechbar. Die Grenzwerte sind Betriebskonfiguration. Die Kosten einer Paarabfrage hängen auch von der Überlappung und räumlichen Verteilung ab. Die Prüfung des kumulierten Quellbudgets erfolgt vor der ersten Geometrieabfrage.

## Messung

Blender 5.3.0 im Hintergrund, isoliertes Profil, fünf Durchläufe pro Probe. Gemessen wurde die Zeit im Blender-Hauptthread einschließlich Dispatcher-Validierung und Revisionen. HTTP, STDIO und UI-Verarbeitung waren außerhalb der Messstrecke.

| Probe | Median | Maximum |
| --- | ---: | ---: |
| Jukebox-Kopie, 18.950 Flächen, sieben Abfragen einschließlich zweier Netzpaarabfragen mit einer Einzelfläche | 2,524 s | 3,093 s |
| Synthetisches Raster, 250.000 Quads, fünf Einzelnetzabfragen | 6,198 s | 7,960 s |
| Synthetisches Raster, 2.100.000 Quads, Vorab-Ablehnung mit `BUDGET_EXCEEDED` | 0,041 ms | 0,249 ms |

Das Einzelnetz überschritt die Warnschwelle von 5 s. Eine frühere Kombination aus dem 250.000-Quad-Raster und einer Einzelfläche wurde nach mehr als 10 s ohne abgeschlossenen Fünferlauf beendet. Ein solches Paar liegt inzwischen über der kombinierten Flächengrenze. Die Einzelmessungen und Fingerabdrücke stehen in [measure-budget.json](evidence/h8-1a/measure-budget.json).

## Reinheit und Vertrag

Wiederholte Antworten einschließlich Revisionen waren gleich. Szenengeometrie, Auswahl, Modus, Datenblockzähler, Dirty-Status und Dateihash der lokalen Jukebox-Kopie blieben gleich. Im Hintergrund war Undo vor und nach den Aufrufen nicht verfügbar (`undo_available_before_and_after: false`). Damit blieb die Undo-Stack-Länge in diesem Lauf nicht messbar und ist für die Abnahme offen.

Die elf Geometriemutanten wurden über vorbereitete analytische Prüffälle erkannt. [Mutationsergebnisse](evidence/h8-1a/measure-mutants.json).

Ein separater lokaler STDIO-Aufruf lief über einen zufälligen Loopback-Port bis zu Blender. Ein Batch mit einem gültigen Ergebnis und drei Abfragefehlern lieferte gültiges Structured Content und genau einen Audit-Eintrag.

Der [Katalogdiff nach Schritt 8](evidence/h8-1a/catalog-measure.json) enthält ausschließlich `blender_measure`. Der S2-Pin bleibt gültig, da `measure` außerhalb der S2-Projektion registriert ist und keine Abhängigkeiten der projizierten Schemas verändert.

## Analyze Geometry mit optionalen Checks

`blender_analyze_geometry` liefert bei einem ausgelassenen oder leeren `checks`-Feld die bisherige Antwort. Bei bis zu sieben Einträgen liefert es zusätzlich je einen Befund in Anfragereihenfolge. Elementindizes und Auswahlhinweise beziehen sich auf die abgefragte Basis- oder Auswertungsgeometrie und ihre `mesh_revision`. Die Antwort deckelt die Indexliste bei 128. `count` zählt alle betroffenen Elemente und `truncated` kennzeichnet die gekappte Liste.

Die Checks rechnen im Objektkoordinatensystem. Wo Toleranzen vorgesehen sind, beträgt die Vorgabe 0,00001 Blender-Einheiten. `tolerance_rel` bezieht sich auf die Diagonale der Bounding Box. Die Spiegelprüfung verwendet standardmäßig die X-Achse, also die Ebene durch den Objektursprung senkrecht zur X-Achse. Eine explizite Ebene kann Punkt und Normale vorgeben.

Die Orientierungsprüfung wertet lokale Kantenkonsistenz und die Volumenrichtung geschlossener Teilnetze aus. Für offene oder inkonsistente Teilnetze bleibt die Gesamtorientierung unbekannt. Die Selbstschnittprüfung erfasst transversale Dreieckskreuzungen. Koplanare Überdeckung und reine Berührung liegen außerhalb dieses Befunds. Die Dickenprüfung verwendet deterministische Stichproben mit höchstens 1024 Strahlen. Ihre Kennzahlen beziehen sich auf erfolgreiche Stichproben und sind heuristisch.

Die Prüfungen teilen sich ein Kandidatenbudget und eine kooperative Zeitschranke von zehn Sekunden. Quell- und ausgewertete Netze unterliegen den Flächen- und Dreiecksgrenzen von Measure. Blender-Operationen wie BVH-Aufbau lassen sich während eines einzelnen Aufrufs nicht unterbrechen.

[Der Katalogdiff nach Schritt 9](evidence/h8-1a/catalog-checks.json) dokumentiert die Änderungen gegenüber `aca3810`.

## Auswertung und Überlappung

`geometry: evaluated` ist die Vorgabe. Für die zulässigen Modifier gilt dieselbe Allowlist wie bei `evaluate_mesh`. Vertragsvektor B5 weicht vom ursprünglichen Vertrag 02 §1 ab: `ARRAY` wird im ausgewerteten Modus mit `GEOMETRY_REJECTED` abgelehnt. Die Basisgeometrie bleibt mit Basisrevision messbar, wenn der Modifier-Stack keinen Fingerabdruck zulässt. G2 verwendet eine Probe des konfigurierbaren BVH-Budgets anstelle des ursprünglichen 8.000-Flächen-Werts.

`volume_overlap: no` weist für den unterstützten Fall Überlappungsfreiheit nach. `not_excluded` und `contact` lassen Überlappung offen. Koplanare Überdeckung und reine Berührung können beide als `contact` erscheinen. Offene und nicht unterstützte mehrschalige Netze erlauben keine verlässliche Innen-/Außen-Aussage. Zentrierung vor Float32-BVH reduziert Rundungsfehler. Bei Weltkoordinaten über 10.000 Blender-Einheiten meldet Measure eine Genauigkeitsnotiz.

Die QS-Textkorrekturen berühren weder die S2-Projektion von `blender_edit_mesh` und `blender_add_modifier` noch deren gepinnte Quellen oder Zod-Version. Der S2-Pin bleibt bestehen. Die Fingerabdrücke des veröffentlichten Katalogs werden für beide Widgetprofile aktualisiert.

## Paarabfragen nach QS #479

Die Ausgangsmessung mit 2 × 250.000 getrennten Quads dauerte 43,289 s. Davon entfielen 1,718 s auf Auswertung und Revisionen, 0,868 s auf Geometriekopien im Weltraum und 0,709 s auf die beiden Blender-BVHs. Die Abstandssuche beanspruchte 33,556 s. Ein Oberflächen-Zeugenpaar, das die positive Untergrenze der Welt-AABBs erreicht, schließt eine kürzere Distanz aus und beendet die Suche frühzeitig.

| Quads je Netz | Distance | Intersects | Ergebnis |
| ---: | ---: | ---: | --- |
| 250.000 | 0,144 ms | 0,128 ms | Vorab BUDGET_EXCEEDED |
| 100.000 | 0,133 ms | 0,135 ms | Vorab BUDGET_EXCEEDED |
| 50.000 | 3,566 s | 3,704 s | 2 BU Abstand |

Für die Grundlast wurde die größte erfolgreiche getrennte Paarprobe als Grenze gewählt. Die koplanare Belastungsprobe bei derselben Grenze lief bis 9,013 s und endete an der kooperativen Zeitgrenze. Das 10-s-Ziel wurde in diesen Proben eingehalten. Dateihash und Szenenfingerabdruck blieben unverändert. [Rohmessungen und Phasen](evidence/h8-1a/measure-large-pair.json).

## Auswahlhinweise im H8-Katalog

Wo ein Analysebefund einen `selection_hint` liefert, kann `blender_select_elements` den Hinweis bei passender Mesh-Revision auflösen. Das Ergebnis gehört zur angefragten Geometrie. Verwende Hinweise aus einer Auswertung nur für eine Auswahl, deren Geometrie und Revision dazu passen.
