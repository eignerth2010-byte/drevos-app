# Erweiterter Temperaturmodus bis 150 °C

## Für wen ist diese Funktion gedacht?

Der Standardmodus bleibt bei **0–120 °C**. Dashboard, Kernziel (0–115 °C), Rauch,
Timer und die bisherigen Bestätigungen bleiben dort unverändert.

Der erweiterte Modus ist ausschließlich für **Drevos Smart 20, Smart 30 und
Smart 50** vorgesehen, wenn die Herstellerbedingungen für 150 °C erfüllt sind.
Vor der Aktivierung muss eine für diese Anwendung geeignete **hitzebeständige
Ersatz-Türdichtung** eingebaut sein. Ein bloßer Austausch gegen eine beliebige
Dichtung reicht nicht. Die für die konkrete Ausführung geltenden Vorgaben und
gegebenenfalls erforderlichen Herstellerupdates beachten. Andere Steuerungen
werden durch die Modellauswahl nicht automatisch kompatibel.

Die Software kann den Einbau der Dichtung und die Eignung des Ofens nicht
physisch prüfen. Die Bestätigung muss sich auf den tatsächlich ausgerüsteten
Ofen beziehen. Der Modus verändert weder das SPS-Programm noch deren
Schutzfunktionen und ersetzt keine erforderliche Herstellerumrüstung.

**Nutzung auf eigene Gefahr. Für Schäden durch diese Erweiterung wird, soweit
gesetzlich zulässig, keine Haftung übernommen. Zwingende gesetzliche Ansprüche
bleiben unberührt. Bestätigungsfenster sind kein Übertemperaturschutz.**

## Installation und Aktivierung

1. Zuerst das Pi-Paket mit Unterstützung für den erweiterten Modus aktualisieren.
   Benötigt werden Gateway **0.3.0** und App **0.8.0** bzw. HA **0.5.0**.
   Danach die passende App/Web-App bzw. HA-Integration aktualisieren. Ein
   App-Update allein hebt keine Grenze auf einem älteren Pi-Dienst an.
2. Ofen im manuellen Celsiusbetrieb verbinden. Die Heizung muss für einen
   Moduswechsel ausgeschaltet sein.
3. In der App die Einstellungen des verbundenen Ofens öffnen. In HA die
   Drevos-Bedienung öffnen; der Moduswechsel ist Administratoren vorbehalten.
4. Den erweiterten Modus auswählen, Smart-Modell angeben und die bereits
   erfüllten Herstellerbedingungen einschließlich der Ersatzdichtung bestätigen.
   Der Moduswechsel wird **einmal** bestätigt.
5. Erst nach der Rückmeldung vom Pi erlaubt das vorhandene Kammer-Eingabefeld
   bis **150 °C**. Eine Kennzeichnung zeigt den aktiven erweiterten Modus.

Es wird dabei weder ein Sollwert übertragen noch die Heizung eingeschaltet.
Der Modus gehört zum verbundenen Pi/Ofen, nicht nur zu einem einzelnen Handy.
Andere verbundene Clients müssen dessen aktuellen Zustand erneut lesen.

## Bedienung und Bestätigungen

| Vorgang | Standardmodus | Erweiterter Modus |
| --- | --- | --- |
| Modus wechseln | Eine Bestätigung für den Wechsel | Eine Bestätigung für den Wechsel |
| Kammer-Sollwert setzen | Bisherige Bedienung | Zwei getrennte Bestätigungen |
| Heizung einschalten | Bisherige Bedienung | Zwei getrennte Bestätigungen |
| Heizung ausschalten | Bisherige Bedienung | Ohne zusätzliche Bestätigung möglich |

Die beiden Bestätigungen gelten im erweiterten Modus auch für Kammerwerte
unterhalb von 120 °C. Kernziel, Rauch und Timer erhalten keine neuen Abfragen.
Eine bereits freigegebene Heizung kann unmittelbar auf einen geänderten
Sollwert reagieren; beide Abfragen weisen darauf hin.
Rezeptphasen übertragen weiterhin nur Werte; ein Heizungs- oder Rauchstart und
ein automatischer Wechsel zur nächsten Phase erfolgen dadurch nicht.

Der Pi verlangt für die geschützten Befehle kurzlebige, einmal verwendbare
Freigaben. Abbrechen, Verbindungsfehler, geänderte Betriebsbedingungen oder
abgelaufene Freigaben lösen keinen automatischen Wiederholungsversuch aus.
Vor erneutem Bedienen den tatsächlichen Zustand prüfen.

## Zurück zum Standardmodus

Heizung ausschalten und den Kammer-Sollwert auf höchstens 120 °C setzen.
Anschließend den Standardmodus auswählen und den Wechsel einmal bestätigen.
Ein zu hoher Sollwert wird weder still gekürzt noch automatisch gelöscht.

Nach einem Neustart des Pi-Gateway-Dienstes gilt wieder der Standardmodus.
**Das schaltet die eigenständig arbeitende SPS nicht aus und setzt deren
Sollwert nicht zurück.** Vorhandene Werte werden weiterhin gelesen; ein neuer
Heizungsstart mit einem Sollwert über 120 °C wird im Standardmodus abgelehnt.

## HA, ältere Apps, Uhren und Autoanzeigen

- Im Standardmodus bleiben bisherige kompatible Clients bedienbar.
- In HA sind Moduswechsel sowie geschützte Kammerwerte und Heizungsstarts
  aktiven Administratoren vorbehalten.
- Im erweiterten Modus müssen Kammerwerte und Heizungsstarts über die neue
  Drevos-Bedienung mit beiden Bestätigungen ausgeführt werden. Ein direkter
  HA-Entitätsdienst oder ein älterer Client kann diese Freigaben nicht ersetzen.
- Uhren ohne diesen neuen Bestätigungsablauf können die geschützten Befehle
  im erweiterten Modus nicht ausführen. Dafür die aktuelle Handy-/Web-App oder
  HA-Drevos-Bedienung verwenden. Ausschalten bleibt möglich.
- Android Auto und die CarPlay-Statusanzeige bleiben reine Anzeigen.

Diese Erweiterung ist keine neue Herstellerfirmware und kein Nachweis eines
physischen Heiztests. Ein angenommener Sollwert allein belegt keine geeignete
Dichtung, Temperaturregelung oder thermische Schutzfunktion.
