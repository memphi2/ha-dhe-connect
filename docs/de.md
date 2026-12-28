# Stiebel Eltron DHE Connect einrichten und nutzen

[Installation](#installation) | [Bedienung](#bedienung) | [Hilfe](#hilfe) | [Updates](#updates)

Du brauchst Home Assistant **2026.10.4** oder neuer und Zugang zum Display des
Durchlauferhitzers. Prüfe zuerst, ob du die lokale Weboberfläche des DHE im
Heimnetz öffnen kannst. Eine Freigabe ins Internet ist nicht nötig.

Die Verbindung ist auch auf Port 8443 **unverschlüsselt**. Die Kopplungsdaten
können in Netzwerkprotokollen stehen. Nutze nur ein vertrauenswürdiges Netz.
Gerätekennungen können im Verlauf landen, wenn du die einzelnen Sensoren für
Produkt-ID oder MAC-Adressen aktivierst. [Datenschutz](../PRIVACY.md)

## Installation

1. **Ab Home Assistant 2026.11:** [Im Marketplace öffnen](https://my.home-assistant.io/redirect/marketplace_repository/?owner=memphi2&repository=ha-dhe-connect&category=integration)
   und **Stiebel Eltron DHE Connect** installieren. **Unter 2026.10 ab 2026.10.4:**
   Die Integration in HACS installieren und Home Assistant neu starten.
2. Unter **Einstellungen > Geräte & Dienste** das erkannte Gerät konfigurieren.
   Fehlt es, über **Integration hinzufügen** nach **Stiebel Eltron DHE Connect** suchen.
3. Das Gerät auswählen oder die IP-Adresse ohne URL und Port eintragen. Der
   Port kommt in ein separates Feld und ist normalerweise **8443**.
4. Den internen Verbrühschutz passend zur vorhandenen Tmax-Einstellung wählen.
   Die Auswahl in Home Assistant ändert die Einstellung im Gerät nicht.
5. Die Kopplung am DHE-Display bestätigen, sobald die Aufforderung erscheint.
   Bei mehreren Geräten jedes einzeln einrichten und nach dem Raum benennen.

## Bedienung

Öffne die Geräteseite und lasse kurz warmes Wasser laufen. Beobachte Durchfluss
und Leistung. Schließe den Hahn wieder. Für das Dashboard sind diese beiden
Werte und die Temperatursteuerung ein guter Anfang.

- **Temperatur:** Der Sollwert lässt sich in Schritten von 0,5 °C ändern.
  **Eine Änderung schaltet die Heizung auch dann ein, wenn sie vorher aus war.**
  Bei aktiver Kindersicherung gilt die niedrigere Temperaturgrenze.
- **Speicher:** Temperatur und Namen einstellen, dann die zugehörige Taste drücken.
  Die Speicher 1 und 2 sind fest vorhanden. Weitere Plätze einzeln aktivieren.
- **Eco:** Gewünschten Durchfluss einstellen und den Eco-Modus einschalten.
- **Timer:** Dauer und angezeigte Einheit prüfen, dann den Timer einschalten.
  Für die Restzeit den optionalen Sensor aktivieren.
- **Verbrauch:** Für den langfristigen Vergleich die Gesamtzähler für Energie
  und Wasser verwenden. Strompreis, Wasserpreis und CO₂-Faktor findest du auf
  der Geräteseite unter **Konfiguration**.
- **Radio und Wetter:** Über **Konfigurieren** Favoriten hinzufügen. Danach den
  Sender oder Wetterort auf der Geräteseite auswählen.

## Hilfe

| Problem | Nächster Schritt |
|---|---|
| Gerät nicht gefunden | Adresse manuell eingeben. Die automatische Suche funktioniert nicht über alle Netzgrenzen hinweg. |
| Neue IP-Adresse | Am bestehenden Eintrag **Neu konfigurieren** wählen. Keinen zweiten Eintrag anlegen. |
| Nach Neustart kurz offline | Verbindungsaufbau abwarten. Bei erreichbarem Gerät den Eintrag einmal neu laden. Wenn alles wieder läuft, nicht neu koppeln. |
| Kopplung abgelehnt | Unter **Einstellungen > System > Reparaturen** den Hinweis öffnen und die Kopplung am Gerät bestätigen. |
| Messwert unbekannt | Nach der nächsten Warmwassernutzung erneut prüfen. Fehlende optionale Entitäten auf der Geräteseite aktivieren. |

Bei anhaltenden Problemen im Integrationsmenü die Debug-Protokollierung
aktivieren, den Fehler einmal auslösen und die Protokollierung wieder ausschalten.
Vor einem [Fehlerbericht](https://github.com/memphi2/ha-dhe-connect/issues/new)
Protokoll und Diagnose prüfen. Keine Adressen, Seriennummern, Zugangsdaten,
Browsermitschnitte oder Backups veröffentlichen.

## Updates

Vor dem Update ein Backup anlegen. Bestehende Einträge behalten. Die angebotene
Aktualisierung installieren und den angeforderten Neustart abschließen.

**Umstieg von 2.0.10 oder älter:** Die neue Entität unter `water_heater` auf der
Geräteseite suchen. Alte `climate`-Verweise in Karten, Szenen und Automationen
ersetzen. Für die Temperatur `water_heater.set_temperature` verwenden. Der Zustand
`electric` bedeutet Heizfreigabe, nicht Wasserfluss. Erneutes Koppeln ist dafür
nicht erforderlich.

## Entfernen

Zuerst die betroffenen Automationen prüfen und den Eintrag unter **Geräte &
Dienste** löschen. Erst nach dem letzten Gerät die Integration über Marketplace
oder HACS deinstallieren. Das Löschen in Home Assistant widerruft keine bereits
erteilte Berechtigung am DHE.

[Englisches Handbuch](README.md) | [Beispiele](examples.md) | [Sicherheit](../SECURITY.md)
