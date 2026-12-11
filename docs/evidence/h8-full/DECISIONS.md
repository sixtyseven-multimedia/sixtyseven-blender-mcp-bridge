# Entscheidungen

- H8-D01. Der neue Schreibpfad nutzt Journal und eine abgetrennte Mesh-Kopie. Der vorhandene Checkpoint-Pfad bleibt außerhalb des neuen Werkzeugs. Damit behält der Basisvertrag sein Verhalten.
- H8-D02. Die Blender-Prüfungen verwenden eine eigene Jukebox-Kopie und ein separates Benutzerprofil im Worktree.
- H8-D03. Die Auswahl gibt bei Indexkriterien Anzahl und Hash der sortierten Eingabe an. Das begrenzt die Rückgabe bei großen Indexlisten.
- H8-D04. Die Richtungs-, Ausdehnungs- und Budgetproben verwenden einheitlich eine kooperative Neun-Sekunden-Grenze. Das Budget umfasst Vertices, Kanten, Flächen und Ecken. Die synthetische Probe nahe der Grenze ist in budgets.json beschrieben.
- H8-D05. Tags werden als Boolesche Attribute aus einer getrennten Werteliste veröffentlicht. Das Journal stellt bei einem Fehler die bisherigen Attributwerte wieder her. Mehrfachbenutzer-Meshes werden abgelehnt, damit der Aufruf nur das benannte Objekt betrifft.
- H8-D06. Loft resampelt nach Bogenlänge. Die Ausrichtung minimiert die quadrierte Distanz zu den zentrierten Punkten des Vorgängerprofils. Glatte Interpolation verwendet vier Teilabschnitte je Eingabeabschnitt.
- H8-D07. Das Körperwerkzeug unterscheidet die drei Modellierverfahren unter solid.kind. Extrusion nutzt beschränkte Konturpunkte und Zwangskanten; die Wand der Rundbox verwendet eine separat orientierte innere Schale.
- H8-D08. Organisieren führt pro Aufruf eine typisierte Aktion aus. Join verbindet lokale Meshes mit nachvollziehbarer Ursprungsrevision und kompatiblen UV-Layern. Collections mit externen Benutzern können nicht gelöscht werden.
- H8-D09. Sweep übernimmt Punkte und Helix direkt sowie POLY-/BEZIER-Einzelsplines. NURBS und modifizierte Kurven werden vor der Veröffentlichung abgelehnt. Das vermeidet einen unbelegten Abtastpfad.
- H8-D10. Apply Transform bietet keep, bounds_center und point als expliziten Weltpunkt. Modifizierte Meshes und Delta-Transforms werden abgelehnt, weil der Beleg die Basismesh-Positionen abdeckt.
- H8-D11. Der vorläufige Katalogrichtwert von 160.000 Bytes steigt nach Messung auf 180.000 Bytes für den Pflichtumfang. Manage Modifiers misst 7.414 Bytes und bleibt unter dem Werkzeugrichtwert von 14.000 Bytes. Die Trennung von replace würde den Gesamtkatalog durch einen zweiten Werkzeugumschlag zusätzlich vergrößern. Die optionalen Modifier bleiben zurückgestellt.
