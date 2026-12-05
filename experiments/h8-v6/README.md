# V6 – isolierter GUI-Prototyp

V6 ist ein Wegwerfversuch. Der Produktcode, die A5-Vorbereitung und der produktive Bridge-Port 8765 werden durch dieses Paket nicht verwendet oder bearbeitet.

## Technischer Nachweis

Blender 5.3.0, GUI-Prozess 20644, eigene Ressourcenverzeichnisse und fabrikneue Wegwerfszene. Die fünf Bilder entstanden je einmal in einem GUI-Timer, bevor der Prototyp einen Vorschaukatalog zur Verfügung stellte. Der Timer prüfte Signatur, 512 × 512 Pixel, Größenlimit, Bildinhalt, unterschiedliche Hashes sowie den unveränderten Zustand von Szene, Kamera, Rendereinstellungen, Auswahl und Datenblockbestand. Der injizierte Fehler in `solid_wire` trat nach Aufbau der temporären Szene auf. Der Datenbestand wurde vollständig wiederhergestellt. Das Laufprotokoll liegt unter `.tmp/h8-v6/run-20261205-133159-39816/technical.json`.

| Modus | Render und Prüfung | Erscheinungsbild |
|---|---:|---|
| scene | 176 ms | Gelbe Stufenkontur vor blauem Hintergrund |
| solid | 99 ms | Blaue Flächen mit sichtbarer Tiefe |
| matcap | 226 ms | Braune Flächenschattierung mit `clay_brown.exr` |
| wireframe | 101 ms | Kantennetz mit freiem Blick durch die Flächen |
| solid_wire | 97 ms | Blaue Flächen mit dunklem Kantennetz |

In allen Bildern sind der seitliche Vorsprung und der Durchbruch erkennbar. Die Zeiten umfassen Erzeugung und lokale Prüfung. Die fünf Dateien sind 211.619–240.659 Bytes groß. Die lokale Discovery prüfte Port 18766, einen einzigen Vorschau-Tool-Eintrag, fünf Ansichtsmodi und die UI-Ressource. Sie hat kein Werkzeug aufgerufen. Der Adapter liefert für die Sichtprüfung die bereits im GUI-Timer erzeugten Bilder über die bestehende Vorschau-UI aus. Er rendert dabei nicht erneut. Die Auslieferung und die Chatty-Wahrnehmung im echten Client stehen aus.

## Start und Zuordnung für die spätere Sichtprüfung

- Die bestehende V6-GUI geöffnet lassen. Ihre Bereitschaft prüfen. Der zugehörige lokale Endpunkt ist `http://127.0.0.1:18766`. Wenn sie beendet wurde, vor einem neuen Renderlauf zunächst die Versuchslage klären.
- Den V1-Testtunnel in seiner eigenen Konsole geordnet beenden. Im Tunnel Manager für denselben Bildtest-Tunnel das Profil `.tmp/h8-v6/apps.v6.json` mit einem eigenen Laufordner verwenden. Der Check des Profils ist bestanden. Das Profil referenziert die vorhandenen Bildtest-Dateien und setzt Preview-Opt-in nur für diesen Testprozess.
- Ausschließlich den privaten Testeintrag aktualisieren und neu auswählen. Chatty bestätigt zuerst `blender_show_preview` als einziges Werkzeug und die fünf `view_mode`-Werte. Ein V1- oder F2-Katalog beendet die Vorbereitung vor dem ersten Aufruf.
- Für `scene` einmal die Parameter `view_mode: "scene", view: "camera", camera_name: "V6 Camera", width: 512, height: 512, samples: 16, format: "png"` senden. Für jeden der vier Modellierungsmodi einmal `view_mode` entsprechend setzen, dazu `view: "iso", focus_names: ["V6 Fixture"], width: 512, height: 512, samples: 16, format: "png"`. Die Kameraangabe entfällt bei den Modellierungsmodi.
- Je Aufruf das Widget prüfen und **Share image with model** verwenden. Danach im nächsten Prompt um eine eigene Beschreibung von Kontur, Öffnung, Flächen und Kanten bitten. Die technische Bildprüfung und Chattys Beobachtung getrennt festhalten. Die technische Referenztabelle vor der Wahrnehmungsprüfung nicht an Chatty geben.
- Je Modus ein Erstaufruf. Insgesamt höchstens drei Wiederholungen, ohne Automatik. Bei Stopp oder fehlender Vorschau den Befund sichern und geordnet zurückbauen. Privaten Eintrag aus der Verwendung nehmen, nur den V6-Tunnel beenden und die eindeutig zugeordnete V6-GUI ohne Speichern schließen. Damit endet das testseitige Opt-in.

## Stopp beim ersten scene-Aufruf

Der private V6-Katalog wurde von Chatty bestätigt (Hippocampus #334). Der erste `scene`-Aufruf erreichte die isolierte Bridge. Das Audit verzeichnet `COMMAND_TIMEOUT` nach 30.035 ms, ohne Auslieferungszähler. Die GUI antwortete weiter mit HTTP 200. Der technische Render-Timer hatte die Bilder vorab erzeugt. Die HTTP-Warteschlange hing an einem separaten, vom Produktcontroller geerbten Timer, dessen Callback auf einen global registrierten Controller zugreift. Der experimentelle V6-Controller wurde direkt erzeugt und war dort nicht registriert. Deshalb bediente der Callback die V6-Warteschlange nicht.

Der Prototyp-Quellcode verwendet jetzt einen eigenen, an seine Instanz gebundenen Queue-Timer. Ein Offline-Test prüfte einmalige Registrierung, Verarbeitung der eigenen Queue, Stopp und Abmeldung. Der laufende Prozess hat diese Korrektur noch nicht geladen. Keine Vorschauwiederholung und kein Neustart nach dem Stopp. Der korrigierte GUI- und Client-Nachweis steht aus.

## Gezielt freigegebener Neustart

Die isolierte V6-GUI wurde mit dem Instanz-Timer neu gestartet. Lauf `run-20261205-135052-9960`, PID 9616, Port 18766. Die fünf PNGs wurden anhand ihrer früheren Hashes übernommen. Der lokale Fehlerfall nach Szenenaufbau stellte den Ausgangszustand erneut her, ohne ein Bild zu rendern. Die interne Probe wurde durch die echte Warteschlange dem GUI-Timer zugestellt: in 103 ms bestätigt, Quelle unverändert, null Bilder ausgeliefert. Health HTTP 200. Der korrigierte Bildtest-Tunnel und der private V6-Katalog wurden dabei nicht umgeschaltet oder neu gestartet. Genau ein erneuter `scene`-Aufruf mit Chatty ist durch den Owner zugelassen.

## V6 scene – Sichtnachweis

Der freigegebene Wiederholungsversuch vom 5. Dezember 2026 war erfolgreich. Im Lauf `run-20261205-135052-9960` verzeichnet das Bridge-Audit genau einen erfolgreichen Vorschauaufruf nach 29 ms. Der Auslieferungszähler zeigt `scene: 1` und für alle anderen Modi null. Der SHA-256-Abgleich des wiederverwendeten `scene.png` mit der technischen Referenz ist grün.

Chatty meldete nach der UI-Übergabe, dass das Bild unmittelbar sichtbar war, und beschrieb den gelb-goldenen asymmetrischen Stufenkörper, den rechten rechteckigen Vorsprung, die annähernd quadratische Öffnung, die matten Flächen ohne Gitternetz und den blaugrauen Hintergrund. Diese Merkmale stimmen mit der technischen Referenz überein. `scene` bestanden. `solid`, `matcap`, `wireframe` und `solid_wire` sind technisch geprüft, ihre Sichtabnahme steht aus. A5 separat.

## V6 solid – Sichtnachweis

Chatty sah nach der Bildfreigabe den asymmetrischen blaugrauen Stufenkörper, den rechten Vorsprung, die quadratische Durchgangsöffnung mit sichtbaren Innenflächen sowie matte Flächen ohne Gitternetz. Die isometrische Tiefe und Schattierung stimmen mit der technischen Referenz überein. Das Audit im Lauf `run-20261205-135052-9960` bestätigt eine erfolgreiche `solid`-Auslieferung in 54 ms. Der Referenzhash stimmt überein. `matcap`, `wireframe` und `solid_wire` haben weiterhin null Auslieferungen. A5 separat.

## V6 matcap – Auslieferung bestätigt, Farbabweichung offen

Das Bridge-Audit bestätigt genau eine erfolgreiche `matcap`-Auslieferung in 25 ms. Der serverseitige Referenzhash von `matcap.png` stimmt überein (Widget-Präfix `cb0e861f87f5`). Chatty meldet unmittelbare Sichtbarkeit und beschreibt Kontur, Öffnung und räumliche Tiefe passend zur Referenz. Der berichtete kühle bläulich-graue, metallische Farbeindruck weicht von der braunen `clay_brown.exr`-Referenz ab. Der Hash im bereits geöffneten Widget kann zeigen, ob das Widget die vorgesehene Datei angezeigt hat. Der serverseitige Hash belegt allein nicht, welches Bild nach der Übergabe im Modellkontext ankam. Kein weiterer Aufruf ausgelöst.

### Owner-Einordnung zu matcap

Der Owner sah im geteilten Bild den braunen Körper mit helleren Oberseiten, dunkleren Seitenflächen und blaugrauem Hintergrund. Die Widget-Kennung war für ihn nicht sichtbar. Bewertung: Bilderzeugung, Bildauslieferung, visuelle Wahrnehmung und Geometrieerkennung jeweils PASS. Der zunächst gemeldete bläulich-graue Farbeindruck bleibt als Abweichung dokumentiert. Für den Nachweis des visuellen Rückkanals ist die Farbabweichung nachrangig und begründet keine Wiederholung. Sichtprüfungen bestanden: scene, solid, matcap (3 von 5). Wireframe und Solid-Wire bleiben offen.

## V6 wireframe – Sichtnachweis

Chatty sah nach der Bildfreigabe den asymmetrischen Stufenkörper, den rechten Vorsprung und die quadratische Durchgangsöffnung. Das dünne bläuliche Kantennetz zeigt Vorder-, Rück- und Tiefenkanten ohne gefüllte Flächen. Der Sichtbefund stimmt mit der technischen Referenz überein. Das Audit bestätigt eine erfolgreiche Wireframe-Auslieferung in 10 ms. Der Referenzhash stimmt überein. Wireframe bestanden, damit vier von fünf Sichtprüfungen. Solid-Wire bleibt offen. A5 separat.

## V6 solid_wire – Sichtnachweis und Gesamtstand

Chatty sah nach der Bildfreigabe den Stufenkörper mit rechteckigem Vorsprung und quadratischem Durchbruch. Die dunklen Kantenlinien waren auf den blickdichten, schattierten Flächen erkennbar. Rückwärtige Kanten erschienen im Gegensatz zu Wireframe nicht durch die Vorderflächen. Das entspricht der Referenz. Das Audit bestätigt eine erfolgreiche Solid-Wire-Auslieferung in 52 ms. Der Referenzhash stimmt überein.

Fünf erfolgreiche Auslieferungen nach dem gezielt freigegebenen Neustart, je eine pro Modus. Der frühere scene-Timeout und die anfängliche Matcap-Farbabweichung bleiben dokumentiert. Technische GUI-Timer- und Rückbauprüfung sowie alle fünf V6-Sichtprüfungen liegen vor. Die V6-Abnahme bleibt beim Owner. A5 ist ein separater Nachweis und wurde nicht ausgeführt.

## Formale Owner-Abnahme vom 5. Dezember 2026

**V6 PASS.** Der Owner hat GUI-Timer, Rückbau und alle fünf Sichtprüfungen ausdrücklich abgenommen. Der initiale Scene-Timeout und die anfängliche Matcap-Farbabweichung bleiben dokumentiert. Die Sichtprüfungen sind abgeschlossen.

Der visuelle Rückkanal ist für die anschließende Integration als reguläres Produktfeature festgelegt. Künftiger Standard ist `BLENDER_PREVIEW_UI=on`, mit explizitem `off` als Möglichkeit zur Deaktivierung und weiterhin bewusster Bildübergabe. Alle fünf Ansichtsmodi werden übernommen. Produkt- und Benutzerdokumentation sind zum Integrationsstand anzupassen. Diese Entscheidung gibt die Vorbereitung frei. Produktänderung, Integration, Merge, Inbetriebnahme und Release bleiben gesonderte Schritte. A5 erfordert einen benannten H8.0-Kandidaten und eine eigene Freigabe.
