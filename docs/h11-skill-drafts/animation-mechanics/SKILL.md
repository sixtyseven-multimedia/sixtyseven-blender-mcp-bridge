---
name: animation-mechanics
description: Entwurf für die Planung einer mechanischen Bewegung in Blender.
---

# Gelenke planen

Vor der ersten Bewegung das Modell in Ruheposition fertigstellen. Für jedes Gelenk Teil, Elternteil, Ursprung, lokale Achse, positiven Drehsinn, Weg und beide Anschläge aufschreiben. Achspunkt und Maßstab in einer benannten Ansicht prüfen.

1. Sitzung und Bildbereich lesen. Am ersten Bild die Animationsrevision und die Objektrevisionen holen.
2. Eine vorhandene XYZ-Drehachse verwenden oder ein Empty auf dem Gelenk anlegen. Das Mesh mit attach verbinden und seine Weltmatrix vergleichen. Die Bewegung liegt auf dem Träger.
3. Pro Gelenk einen lokalen Kanal in Metern oder Radiant wählen. Für mehrere Umdrehungen Winkel fortzählen. Für eine starre Kopplung Quelle, Faktor und Offset an den beiden Anschlägen kalibrieren. Für einen Wechsel des Trägers die beiden Aufnahmen am gleichen Bild ausrichten.
4. Den gesamten Plan mit validate_only prüfen. Nur bei unveränderten Revisionen ausführen und vorherige Kanäle sichern. Bei Konflikten neu lesen. Keine fremde Action überschreiben.
5. Die beiden Endlagen und jeden Trägerwechsel anhand benannter Bilder und Messwerte belegen.
