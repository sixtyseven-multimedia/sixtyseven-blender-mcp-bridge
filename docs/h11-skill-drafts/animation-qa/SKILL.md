---
name: animation-qa
description: Entwurf für die Abnahme von Blender-Animationen vor der Übergabe.
---

# Bewegungsprüfung

Für jedes bewegliche Teil vorab Grenzwerte für Position, Winkel und Fuge festhalten. Jedes Bild in Paketen bis 64 mit evaluate_animation auswerten. Beim Paketwechsel das letzte Bild wiederholen, damit kein Schritt fehlt.

- Achspunkte, Endanschläge und den größten Schritt mit den Sollwerten vergleichen. Vor und nach jedem Griffwechsel Lage und Winkel einzeln prüfen.
- Alle gefährdeten Paare messen. Unklare Volumenlage offen melden. Berührung und vollständig eingeschlossene Körper gesondert prüfen.
- Vorwärts, rückwärts und in gemischter Folge dieselben Weltmatrizen je Bild verlangen. An einer freigegebenen Kopie nach erneutem Laden ohne automatische Skriptausführung wiederholen.
- Vier bis acht benannte Bilder als Kontaktbogen ausgeben. Die Bildnummern mit der Zeitleiste vergleichen. Widget und Bildinhalt getrennt prüfen.
- Ruhebild, Kamera, Einstellungen und Revisionen am Schluss abgleichen. Nur durch Messwerte oder konkrete Ansichten belegte Aussagen melden.
