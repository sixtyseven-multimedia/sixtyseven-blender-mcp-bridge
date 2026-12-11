# H9-Restnachweise aus #574

M12c entfernt ausschließlich die obere Kantenprüfung. Die neue Probe
überschreitet die Kantenlängen für PNG und HDR bei einer jeweils nur
ein Pixel breiten bzw. hohen Grafik. Sie bleibt damit weit unter dem
Gesamtpixelbudget. Die Probe prüft auch beide zulässigen Kantenwerte.

`expected running to be 1` stammt aus `Child.exited(3000)`. Der
Testhelfer meldet `running`, wenn das Kind bis zum Beobachtungsende
noch keinen Exit geliefert hat. Der frühere Durchlauf unter paralleler
Blender-Renderlast belegte daher ein abgelaufenes Wartefenster, keinen
falschen Exitcode. Die genaue CPU-/I/O-Aufteilung des historischen
Laufs ist nicht rekonstruiert. Für diese beiden Startverweigerungen
gilt jetzt eine eigenständige 10-Sekunden-Exitfrist mit ausreichend
Zeit für beide Kindprozesse. Exitcode 1, leerer stdout und die beiden
spezifischen Ablehnungsgründe bleiben Pflicht. Der Vollauf verwendet
einen Worker ohne parallele Blender-Renderlast.

Bei gleichzeitigem Render- und Cleanup-Fehler bleibt der erste Fehler
erhalten. Die Cleanup-Anzahl ergänzt technische Fehlerdetails, alle
temporären Ressourcen werden weiterhin versucht. Schlägt nur das
Aufräumen fehl, liefert die Vorschau weiterhin einen Fehler.

## Ergebnis

Vitest 23/23 Dateien, 290 bestanden, ein bestehender umgebungsabhängig übersprungener Test, Exit 0. Laufzeitmutanten 9/9 einschließlich M12c erkannt.

R4 vergleicht dieselben Masken und dieselbe Kamera in beiden On/Off-Paaren. Werte sind Differenzen der dekodierten Vorschauhelligkeit, keine photometrische Einheit.

| Seed | Emitter Δ | Nachbar Δ | Ferne Kontrolle Δ |
| --- | ---: | ---: | ---: |
| 17 | +0.56850 | +0.05828 | +0.00174 |
| 47 | +0.57022 | +0.05836 | -0.00008 |

Das Nachbarlicht ist in beiden Seeds messbar. Die fachliche Bewertung seiner gewünschten Sichtbarkeit bleibt Teil des visuellen Urteils; es wurde keine nachträgliche Bestehensschwelle angewandt.
