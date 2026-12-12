# H10 · Technischer Prüfbericht

Lokaler Entwicklungsstand `f28c1a28c185acc83e3978edbf044eebc8eeb675` auf `dev/h10`. Basis ist `e41717c`. Blender 5.3.0 lief im Hintergrund mit Werkseinstellungen und OpenGL. Die Beispiele verwenden absichtlich einfache Testobjekte. Die Produktion und die Jukebox-Dateien blieben außerhalb des Versuchs.

## Bildvergleich

Die Bilder sind PNG-Vorschauen mit 256 × 256 Pixeln. Links steht jeweils die Referenz. Die Messdaten liegen in [images.json](images.json), [isolation.json](isolation.json) und [review.json](review.json). Die Koordinaten der Messflächen und die Szenen stehen in [h10_images.py](../../../scripts/h10_images.py) und [h10_isolation.py](../../../scripts/h10_isolation.py).

| Versuch | Referenz | Änderung |
|---|---|---|
| Direkte Beleuchtung in Cycles | ![Beide Flächen beleuchtet](CYCLES_direct.png) | ![Nur der Würfel empfängt Licht](CYCLES_direct_link.png) |
| Sonnenhöhe in EEVEE | ![15 Grad](BLENDER_EEVEE_sky15.png) | ![60 Grad](BLENDER_EEVEE_sky60.png) |
| Neutraler Materialersatz in Cycles | ![Roter Würfel](CYCLES_base.png) | ![Neutrale Ansicht](CYCLES_neutral.png) |
| Reflexion in EEVEE | ![Unsichtbare Karte allein](BLENDER_EEVEE_mirror.png) | ![Karte mit zusätzlicher Area-Leuchte](BLENDER_EEVEE_mirror_area.png) |
| Fokus in Cycles | ![Unscharf](CYCLES_blur.png) | ![Scharf](CYCLES_focus.png) |
| Volumen in Cycles | ![Leuchtendes Volumen](CYCLES_volume.png) | ![Mit Bloom](CYCLES_volume_glow.png) |
| Bloom in EEVEE | ![Ohne Effekt](BLENDER_EEVEE_lamp.png) | ![Dezenter Effekt](BLENDER_EEVEE_subtle.png) |

## Messungen

Die Helligkeiten sind aus den dekodierten Vorschaubildern berechnet. Die Einzelzeiten schwanken mit der Systemlast.

| Kriterium | EEVEE | Cycles | Einordnung |
|---|---|---|---|
| P1 Lichtverknüpfung | Empfänger 100 %, Wand 3,7 % | Empfänger 100 %, Wand 3,5 % | Direkter Test mit abgeschalteten indirekten Reflexionen. Im ursprünglichen Cycles-Bodentest mit indirektem Licht blieben am Empfänger nur 72 % statt 90 %. |
| P2 Reflexion | 32,8× mit Area-Leuchte | 34,2× mit Karte | Die Karte allein liefert in EEVEE keine ausreichende Spiegelung. Die zusätzliche Leuchte hat deaktivierte Diffus- und Volumenanteile. Im Kamerabild unterscheiden sich die verdeckte Testfläche und der Hintergrund in beiden Engines um weniger als 0,001 Luma. |
| P3 Neutralansicht | Rot 0,791 → 0,439 | Rot 0,869 → 0,475 | Der Originalzustand wurde wiederhergestellt. |
| P4 Sonne | Sichtbar kürzerer Schatten | Sichtbar kürzerer Schatten | Bei 15° und 60° kein Highlight-Clipping. Das Verhältnis zwischen linker Bodenfläche und beleuchteter Referenz steigt in EEVEE von 0,704 auf 0,996, in Cycles von 0,673 auf 0,994. |
| P5 Dunst | Lokales Mittel 0,601 | Lokales Mittel 0,613 | Globaler Dunst bei Sonne löst HAZE_KILLS_SUN aus. |
| P6 Lichtkegel | 25,4× heller | 20,6× heller | Streuung innerhalb der Cycles-Messfläche 1,82 % des Mittels. |
| P7 Emission | Ring 28,1× | Ring 23,1× | Im Kern 0 % Clipping. Die Abweichung im Farbwinkel des Bodens beträgt 0,73° in EEVEE und 14,44° in Cycles. Die Messung betrifft das Volumen mit Bloom. Beleuchtung des Bodens durch indirektes Licht bleibt in EEVEE eingeschränkt. |
| P8 Schärfe | 130× | 34,6× | Laplace-Varianz im Fokus gegenüber Fehlfokus. Änderung der mittleren Helligkeit gegenüber deaktivierter Tiefenschärfe unter 0,02 %. |
| P9 Bloom | Ring 3,06× | Ring 3,08× | Stärke 0,08 und Größe 0,38. Die entfernte Kontrollfläche änderte sich um weniger als 0,2 %. Das stärkere Beispiel hellt den Hintergrund sichtbar auf. |
| P10 Rig | Gleicher Mittelwert | Gleicher Mittelwert | Gleicher Name erzeugt kein zweites Rig. |
| P11 Rücknahme | Zustand geprüft | Zustand geprüft | Materialersatz, Effektstatus, Datenblocklisten, Modifikatoranzahl und Abbruchpfade geprüft. Kein vollständiger Binärvergleich der Szene. |
| P12 Laufzeit | 4,79 s | 6,08 s | 512², 16 Samples, lokales Volumen. Zweiter Lauf 0,78 s und 5,09 s. |

## Verträge und Grenzen

- Der Katalog enthält mit Widget 67 Werkzeuge bei 202.236 Byte und ohne Widget 66 Werkzeuge bei 196.389 Byte. Die Gesamtgrenze bleibt 210.000 Byte. Die Einzelgrenze für configure_render stieg nach Messung von 4.000 auf 4.400 Byte.
- TypeScript, UI-Typprüfung und ESLint liefen ohne Befund. Die Prüfungen wurden mit den vorhandenen Node-Modulen und Blender-Python direkt ausgeführt. npm war im Suchpfad nicht verfügbar.
- 121 Python-Tests und 38 Blender-Laufzeitsuiten bestanden. Die optionalen externen Font-Fixtures waren nicht eingebunden.
- Zu den Node-Prüfungen gehören 154 erfolgreiche Unit- und Integrationstests, ein übersprungener Test, 20 Schema-Vertragstests und 117 Tests der Vertragsprüfung und Bridge-Isolation. Bei gleichzeitigen Läufen gab es Zeitüberschreitungen. Die betroffenen Gruppen bestanden getrennt. Der spätere Timeout beim Aufräumen der Skill-Suite trat bei der gezielten Wiederholung mit längerem Hook-Zeitlimit nicht auf.
- Die Messung mit 200 Lichtern und 50 Wiederholungen ist in [H10.md](../../H10.md) erläutert. [budgets.json](../../../contract/budgets.json) enthält lokale Messwerte. Die Modellparameter für Renderzeit und Speicher sind vorläufig. Ein bereits laufender nativer Render kann erst nach Rückkehr in Python abgebrochen werden.
- Ein separater technischer Review und die gestalterische Abnahme stehen aus. Die Pakete unter [h10-skill-drafts](../../h10-skill-drafts) sind inaktiv. Kein Merge, Push oder Rollout.
