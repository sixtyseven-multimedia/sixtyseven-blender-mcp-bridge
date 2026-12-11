# H8 Anforderungen

| Anforderung | Stand | Nachweis |
| --- | --- | --- |
| R-P0-1 | verifiziert | h8-1a-ref (9a40ef5), Abnahmeakte H8.1a und Claudes #484 |
| R-P0-2 | verifiziert | h8-1a-ref (9a40ef5), Abnahmeakte H8.1a und Claudes #484 |
| R-P0-3 | verifiziert | h8-1a-ref (9a40ef5), Abnahmeakte H8.1a und Claudes #484 |
| R-P1-1 | verifiziert | Auswahlkern, Blender-P1-Test, Budgetsonde, öffentliche Auswahl, Kantenextreme und Auswahlhinweis aus dem Analysebefund. |
| R-P1-2 | verifiziert | Abgetrennte Mesh-Kopie, Journal und gezielte Rückrollinjektionen. Bestehende Operations-ID-Maschinerie über authentifizierten Loopback für Tags, Mesh-Familie und Fase geprüft. |
| R-P1-3 | verifiziert | Blender-P1-Test. Parent, Collections, Modifier, Material und Sichtbarkeit geprüft. |
| R-P1-4 | verifiziert | Journal sammelt created, modified, hidden und deleted. Veröffentlichte Schreibwerkzeuge liefern ihre Änderungsquittung. |
| R-P1-5 | verifiziert | Domänentypisierte Rollen in Konstruktion und Deformation sowie getestete Fasenflächen und -randkanten. Ergebnistags bleiben als Attribute erhalten. |
| R-P1-6 | verifiziert | Vorhandene Revisionen wiederverwendet. Rücknahme, Tags gegenüber Mesh-Revision und Fehler bei falscher Revision geprüft. |
| R-P1-7 | verifiziert | Registrierte Werkzeugverträge, Golden-Dateien, S2-Review und direkter Vergleich gegen h8-1a-ref. |
| R-P2-1 | verifiziert | Öffentlicher Leseaufruf, Blender-P1/P2-Probe, Katalog und Vertragstests. |
| R-P2-2 | geparkt, begründet | Claude #493: Die S2-Positivliste bleibt wegen des Hermes-/Host-Kompatibilitätsrisikos unverändert. Mit `select_elements` die passenden Basismesh-Indizes ermitteln, für dieselbe Geometrie `get_mesh.revision` als `expected_revision` lesen und die Indizes an `edit_mesh` mit `selection.mode: "indices"` übergeben. Rollen sind in unterstützten Modellieraufrufen verfügbar. `edit_mesh` selbst akzeptiert `all` und `indices`. |
| R-P2-3 | verifiziert | Isolierter Blender-Loopback: atomare Rücknahme, getrennte Revisionen und Wiederholung ohne zweiten Schreibvorgang. |
| R-P3-1 | verifiziert | Pflichtvarianten und die additiven Bevel-, Subdivision-, Solidify- und Mirror-Felder im Blender-Orakel. Optionale Modifier bleiben angesichts des Gesamtkatalogbudgets zurückgestellt. |
| R-P3-2 | verifiziert | Blender modifier summary/full und Legacy-Default; 41 Vertrags-, Katalog- und Integrationsprüfungen |
| R-P3-3 | verifiziert | Typisierte Stack-Aktionen im isolierten Staging, Rollback nach Schreibfehler und Präfix-Apply gegen evaluate_mesh. Fremdtypen, Custom-Bevel-Stacks und nicht belegte externe Auswertung werden abgelehnt. |
| R-P3-4 | verifiziert | Neuer Variantentransform mit analytischen Weltpunkten, positiver Orientierung nach Spiegelung, unveränderten Kindern, Rollback und Ablehnung von Mehrfachbenutzer-Meshes. |
| R-P3-5 | verifiziert | Analytische Einzelkante und gewichtete Kante, Custom Profile, Rollen und Tags, Budgetprobe, Rollback und authentifizierte Wiederholung. |
| R-P3-6 | verifiziert | Default und drei Solver gegen analytisches Volumen; Bestandskatalog bis auf das neue Feld und Beschreibung bitgleich |
| R-P3-7 | verifiziert | Weighted Normal, feste Arrays, Weld ohne Gruppe und Triangulate in der Positivliste. Boolean mit externem Operand wird weiterhin abgelehnt. |
| R-P3-8 | verifiziert | Schemagröße je Werkzeug und direkter Katalogvergleich. Gesamtkatalog 178.013 / 173.266 Bytes, begründeter Richtwert 180.000 Bytes. |
| R-P4-1 | verifiziert | 13 Topologie-Orakel und 13 Rückrollproben. Atomare Rolle und Ergebnistag, Attributmatrix und Jukebox-Lauf. |
| R-P4-2 | verifiziert | 11 Blender-Orakel und 11 Rückrollinjektionen. Bitgleichheit außerhalb der Falloff-Maske, lokale Rollen, Weltpivot, UV/Farben/Tags/Materialslots sowie Jukebox-Probe geprüft. |
| R-P4-3 | verifiziert | 16 analytische Blender-Orakel, 16 Rückrollproben und Fehler bei Veröffentlichung eines zweiten Teils. Attributmatrix und Jukebox-Lauf. |
| R-P5-1 | verifiziert | Prisma mit Loch und Lochmuster, Bogen, Rotationskörper mit Modulation, Rundbox und Hohlschale. Analytische Blender-Orakel, Vorabgrenzen, Katalog und Vertrag geprüft. |
| R-P5-2 | verifiziert | Lochprofil, Kurvenpfad und Profilkurve, Rundung, Helix, geschlossener Pfad und Skalierungsstationen im Blender-Test. Grenzmessung und Vertragsgate bestanden. |
| R-P5-3 | verifiziert | Additives Loft, analytisches Volumen im Blender-Test, negativer Konturfall und 20/20 Vertragsprüfungen. |
| R-P6-1 | verifiziert | Blender-Sonde für lokale Mesh-Objekte, Parent-Rollback, Collections, Join, Material- und UV-Werte. Verlinkte Daten und nicht nachweisbar erhaltbare Attributlagen werden abgelehnt. |
| R-P7-1 | optional, Gate offen | Schnittabfragen setzen die lokalen Gates P1–P6 voraus. |
| R-P7-2 | optional, Gate offen | Kontaktabfragen setzen die lokalen Gates P1–P6 voraus. |
| P8 | teilweise verifiziert | Windows-Schlussregression, beide Versionsrichtungen, Werkzeugabgleich, Doku und Bericht liegen vor. Claude hat `6ecd59a` mit Auflagen abgenommen (#494). Der Linux-Toleranzvergleich steht aus. |
