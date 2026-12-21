# Tourenpilot Status

Erreichbarkeits-Überwachung und Status-Seite für Tourenpilot, ohne fremden Dienst.

- `.github/workflows/check.yml` prüft alle 5 Minuten die Adressen aus `targets.json` (`check.py`, nur Python-Standardbibliothek).
- Eine Störung gilt erst nach drei fehlgeschlagenen Versuchen im Abstand von 10 Sekunden. Dann öffnet sich ein Issue „Störung: …“ – GitHub schickt dazu eine Benachrichtigung. Antwortet die Adresse wieder, wird das Issue mit der Dauer kommentiert und geschlossen.
- Der Verlauf (90 Tage, letzte 30 Störungen) liegt als `status.json` im Zweig `data`; `index.html` (GitHub Pages) zeigt ihn an.

Weitere Adresse überwachen: Eintrag in `targets.json` ergänzen.
