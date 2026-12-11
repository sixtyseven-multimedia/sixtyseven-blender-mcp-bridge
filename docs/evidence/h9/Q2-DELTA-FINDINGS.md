# H9 Rev. 2 – Q2-Delta zu #570

Grundlage ist Claudes Q2-Matrix. Das Teilurteil technischer Kern GO und
Gesamtfreigabe NO-GO bleibt bis zum unabhängigen Delta-Urteil bestehen.

| Befund | Behandlung | Nachweis oder offener Punkt |
| --- | --- | --- |
| B1 M3 | Der Undo-Callback kehrt erfolgreich zurück, stellt den g2-Stand aber nicht wieder her. | `test_revision_verifies_silent_bad_undo` verlangt ROLLBACK_INCOMPLETE mit verschiedenen Revisionen. |
| B1 M5 | Ein korrekter Präfix mit verbotenem Suffix und ein überlanger STRING prüfen den vollständigen Match. | `test_property_pattern_consumes_whole_input`. |
| B1 M11 | Eine kleine Datei trifft exakt die Byte-Grenze. Die überschreitende Datei darf den nächsten Leseschritt nicht erreichen. | `test_oversize_refused_before_read`. |
| B1 M12 | HDR-Header auf beiden Seiten der Pixelgrenze mit zulässigen Kantenlängen. | `test_pixel_area_independent_of_edge` dekodiert keine Riesendatei. |
| B1 M13 | Valide Interface-Ops unter und über dem realen Serialisierungsbudget. | `test_patch_bytes` prüft die Engine vor Graphzugriff. |
| B1 M14 | 128 Engine-Ops passieren die Vorprüfung, 129 werden vor Prepare abgewiesen. Die Wire-Validierung hält denselben Cap unabhängig fest. | `test_operation_count_before_preparation`. |
| B1 M10/M15 | Kanonisches Pfadziel, Identität des geöffneten Ziels und dessen endgültige Containment-Prüfung werden separat geprüft. Der bestehende Blender-Junction-Test deckt den echten Dateisystemfall ab. | `test_containment_stages_independently`. |
| B2 | Eigenständige Vergleichsszene und Nahaufnahmen mit bekanntem Volumen, 4-mm-Pane, 220-mm-Block und kontrastreichen Streifen. | P‑13-Delta-Bilder, Bridge-Materialgraphen und Kameradaten. Sichtprüfung durch Chatty und André offen. |
| B3 | Material-Workflows, Definitionsformat, A1–A15, Aufnahmeprotokoll und geprüfte Blender-Version sind dokumentiert. | `docs/MATERIAL_WORKFLOWS.md`, `docs/BRIDGE_MATERIAL_FORMAT.md`, `docs/H9_ADRS.md`, CONTRIBUTING und LIMITATIONS. |
| B4 | Zwei private A/B-Arme mit gleichbleibendem Quellcode, Ausgangsszene und Werkzeugkatalog vorbereitet. | Praxisdurchführung durch Chatty sowie fachliche, autorunabhängige Skill-Prüfung offen. |
| N1 | Beide veröffentlichen `group_name`-Beschreibungen nennen den exakten Shader-Node-Group-Namen. | Nur Beschreibungsdeltas in den betroffenen JSON-Schemas. |
| R1 | Integritätsrisiko. Import behält validierte Bytes gepackt und setzt keinen dauerhaften externen Blender-Dateipfad. Der relative Quellenhinweis und Quellhash bleiben erhalten. | Nach Austausch der Quelldatei lädt Blender weiterhin den gepackten Schnappschuss. Das bisherige Pack-Kommando bleibt für generierte oder ältere ungepackte Bilder verfügbar. |
| R2 | Integritätsrisiko. Auch nach fehlgeschlagenem Szenenabbau werden übrige temporäre Daten entfernt. Die Vorschau-Datei wird auch bei fehlgeschlagenem Restore abgeräumt. | Fault-Injection-Test und betroffene Blender-Suiten. Blenders vorbestehender Render-Result-Datenblock bleibt bestehen. |
| R3 | Bewusste g2-Entwurfsentscheidung. Positionsrundung auf 0,01 steht in der genehmigten Spezifikation. | Dokumentiert in ADR A3; unverändert. |
| R4 | Test- und Bewertungslücke. Historischer Nachbarausschnitt +0,053 gegenüber 0,266 aus. Der bisherige Wert belegt einen Effekt, keine fachliche Akzeptanz. | Vor Q2-Bewertung feste Masken für Quelle, direkt angrenzende Zone und entfernte Kontrolle, identische Kamera/Belichtung/Samples, zwei Vergleichsrender mit unabhängigen Seeds. Bewerte Richtung, Ausdehnung und Sichtbarkeit des Streulichts gegen den Brief; keine rückwirkend gesetzte Schwelle. |
| R5 | Vollständige verfügbare Bildsammlung für P‑1 bis P‑12 einschließlich Zuordnung P‑8/P‑10 zur P‑13-Szene. | Chattys Vollsicht offen. Stichtests bleiben als solche ausgewiesen. |

Die Laufzeitmutanten laufen separat von den TypeScript-Vertragsmutanten
in wegwerfbaren Kopien. Die neue Glas-/Metall-Geometrie und Lichtanordnung
sind native Prüfvorrichtungen. Materialaufbau, Graphpatch, Zuweisung,
Renderkonfiguration und Bilder stammen aus regulären HTTP-Operationen
der isolierten Bridge. Die ursprüngliche P‑13-Assembly hatte eine dunkle,
nahezu strukturlose Fläche hinter beiden Glasstücken. Die variierende
Hintergrundstruktur und oblique Perspektive isolieren Transmission,
Reflexion und die Brechungsdifferenz, ohne den Glasshader zu ändern.

Produktiver Connector, Linux-CI und finale Q2-Freigabe bleiben offen.
