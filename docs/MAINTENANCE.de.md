# Fernwartung und Werteprüfung

[English](MAINTENANCE.en.md) · [Materialliste](HARDWARE.md) · [Pi und App installieren](INSTALLATION.de.md)

Mit App/Web-App **0.7.0** und Pi-Gateway **0.2.0** gibt es eine freiwillige Fernwartung. Sie ist nach Installation **ausgeschaltet**. Ein zusätzlicher Hintergrunddienst nimmt lokal Anfragen entgegen; eine Verbindung für den Wartenden öffnet er erst nach deiner Freigabe. Die normale Ofenkopplung bleibt erhalten.

## Bestehenden Pi einmalig aktualisieren

**Diese Befehle im Terminal des Raspberry Pi eingeben**, nach der Anmeldung per SSH. Nicht im Home-Assistant-Terminal ausführen. Speicherkarte und vorhandene Installation weiterverwenden.

Auf älteren Installationen fehlt der neue kurze Updatebefehl noch. Deshalb zuerst einmalig:

```sh
curl -fsSL https://raw.githubusercontent.com/eignerth2010-byte/drevos-app/main/scripts/setup-pi.py -o /tmp/drevos-setup.py
sudo python3 /tmp/drevos-setup.py
```

Anschließend reichen für weitere Pi-Updates:

```sh
sudo drevos-update
```

Der Helfer lädt das offizielle kleine Pi-Paket, prüft dessen SHA-256-Prüfsumme und bereitet eine neue Programmumgebung vor. Zugangsdaten, Ofenkopplung, Leseadressen und bisherige Bedienfreigabe bleiben erhalten. Gateway und gegebenenfalls App-Verbindung werden kurz neu gestartet. Eine laufende Wartung bekommt den erneuerten Wartungsdienst erst nach ihrem Ende. Es werden keine Sollwerte oder SPS-Ausgänge gesetzt.

**HA ist schon eingerichtet:** Derselbe Pi genügt; keine zweite Installation an der seriellen Schnittstelle starten. Für eine Bedienung der Wartung in der App zusätzlich einmalig `sudo drevos-update --cloud` ausführen und die [App koppeln](HA-UND-APP.de.md). Die reine HA-Anbindung benötigt für die Werteprüfung keinen Fernzugriffsdienst.

**Die App läuft schon:** Pi einmal wie oben aktualisieren und die neue Handy-App über die bisherige installieren. Nicht vorher löschen, damit die Kopplung erhalten bleibt. Die Web-App aktualisiert sich beim erneuten Öffnen mit Internetverbindung. iPhone-App und Web-App sind unterschiedliche Installationen; eine native iPhone-Datei muss mit deinem Apple-Team signiert werden.

## Fernwartung einschalten und beenden

1. In der gekoppelten App **Gerät → Fernwartung** öffnen.
2. Den beschriebenen Vollzugriff lesen und **Vollzugriff für 15 Minuten freigeben** wählen.
3. Sobald **Bereit** erscheint, den privaten Wartungscode kopieren und nur deinem Wartenden weitergeben. Der Code beginnt mit `DVS1-`. Er ist nicht der normale Kopplungscode.
4. Der Wartende öffnet in seiner App **Info → Als Wartender verbinden** und gibt den Code ein. Eine eigene Ofenkopplung ist dafür nicht nötig.
5. Du siehst die verbleibende Zeit und den verbundenen Wartenden. Mit **Fernwartung jetzt beenden** kannst du den Zugang jederzeit schließen. Spätestens nach Ablauf endet er automatisch.

**Was die Freigabe erlaubt:** vollständiges Lesen und Schreiben auf dem Pi mit Systemrechten, etwa Dateien, Konfiguration, Programme und Dienste reparieren. Für einzelne Aktionen wird nicht erneut nachgefragt. Laufende Wartungsbefehle werden beim Beenden/Ablauf abgebrochen; bereits vorgenommene Änderungen bleiben bestehen. Der Zugang wird nach Neustart nicht automatisch wieder aktiviert. Eine Person mit Systemrechten kann auch dauerhafte Systemänderungen vornehmen: Teile den Code nur mit einer Person, der du diesen Zugriff geben möchtest.

Auf dem Pi geht es ebenfalls:

```sh
sudo drevos-maintenance start
sudo drevos-maintenance status
sudo drevos-maintenance stop
```

`start` zeigt den privaten Code lokal an. `status` blendet ihn standardmäßig aus; `sudo drevos-maintenance status --show-code` zeigt ihn bei Bedarf erneut. Nicht öffentlich posten oder in Screenshots mitgeben.

Es sind kein Benutzerkonto, kein VPN und keine Router-Portfreigabe erforderlich. Die Verbindung verwendet den vorhandenen verschlüsselten Vermittlungsdienst. Die Funktion kostet Nutzer nichts; die Nutzungsgrenzen des kostenlosen Betreiber-Tarifs gelten auch für Wartung.

## Bei der Einrichtung alle Werte vergleichen

Im Gerät-Tab **Werte mit dem Display vergleichen → Werte jetzt ablesen** wählen. Oder auf dem Pi:

```sh
sudo drevos-maintenance verify
```

Das Programm liest die 15 unterstützten Werte: tatsächliche Temperaturen, Solltemperaturen, Rauchstärke, Timerwerte sowie die unterstützten Betriebszustände. Für jeden Wert **Stimmt**, **Weicht ab** oder **Nicht prüfbar** wählen; bei Abweichung den wirklichen Displaywert eintragen. Der Bericht bleibt privat auf dem Pi unter `/var/lib/drevos-maintenance/verification.json`. Das Programm ändert dadurch keine Schreibfreigabe.

## Falsche Isttemperaturen: D300–D319 durchsuchen

1. Ofen im Handbetrieb ruhen lassen: Heizung, Rauch und Timer aus.
2. **Temperaturadresse finden** öffnen und **Kern** oder **Kammer** auswählen.
3. Den tatsächlichen Wert am Ofendisplay eingeben, z. B. `52,5` oder `-2,2`, und vergleichen.
4. Die Temperatur des gewählten Fühlers verändern, einen neuen Displaywert abwarten und erneut vergleichen. Zum Beispiel den Kernfühler mit der Hand wärmen und danach abkühlen lassen. Dafür keine Heizung starten.
5. Mindestens drei unterschiedliche Displaywerte mit insgesamt mindestens 0,5 °C Abstand vergleichen. Das Programm liest jedes Mal frisch ausschließlich **D300 bis D319**. Es sucht vorzeichenbehaftete Rohwerte mit Faktor 10.
6. Nur ein übereinstimmender Registerverlauf wird automatisch als Leseadresse gespeichert. Mehrdeutige oder fehlende Treffer verändern nichts. Danach die neu gelesene Temperatur nochmals mit dem Display vergleichen.

Sind beide Fühler vertauscht, kann zunächst ein Adresskonflikt erscheinen. Innerhalb derselben Prüfung auch den anderen Fühler suchen; zwei unabhängig bestätigte Zuordnungen können gemeinsam übernommen werden. Eine Suche läuft höchstens zehn Minuten und hat maximal acht Vergleiche; danach neu beginnen.

CLI für den Kernfühler:

```sh
sudo drevos-maintenance search core
```

Für die Kammer `core` durch `chamber` ersetzen. Die Übernahme ändert `temperature_registers` in `/etc/drevos/gateway.json` und lädt die Lesezuordnung neu. Die Suche schreibt keine SPS-Register und schaltet den Ofen nicht ein. Die bisherigen Standardadressen bleiben D311 und D312, bis eine andere Adresse bestätigt wurde. Passende Lesewerte bestätigen keine ungeprüften Schreibadressen anderer Steuerungen.

## Wenn etwas nicht funktioniert

| Meldung / Situation | Was tun? |
| --- | --- |
| `drevos-update: command not found` | Zuerst die beiden Befehle zur einmaligen Aktualisierung oben ausführen. |
| „Pi-Update erforderlich“ | Pi aktualisieren; danach App erneut verbinden. Bei fehlender Verbindung zuerst Pi und Netzwerk prüfen. |
| Wartung bleibt bei „Verbindung wird aufgebaut“ | Internetverbindung des Pi und richtigen Relay-Endpunkt prüfen; Freigabe ggf. beenden und neu beginnen. Keine Router-Portfreigabe einrichten. |
| Code abgelaufen oder Sitzung belegt | Besitzer beendet die alte Freigabe und startet eine neue. Codes werden nicht verlängert. |
| Befehl nicht bestätigt | Status prüfen. Schreibbefehle nicht blind wiederholen: Sie könnten bereits ausgeführt worden sein. |
| Keine Temperaturadresse gefunden | Displaywert, °C-Einheit und tatsächliche Veränderung prüfen. Suchbereich nicht ungeprüft erweitern; Vergleichsbericht für die Wartung verwenden. |
| Ofenwerte fehlen | Kabel, Ofenversorgung und Gateway prüfen. Nur ein Dienst darf die serielle Schnittstelle verwenden. |

Für Wartende mit PC kann das Python-Paket zusätzlich `drevos-maintenance connect` bereitstellen. Der Code wird verdeckt abgefragt, nicht als Befehlsargument übergeben. Nicht interaktive Reparaturen verwenden `--code-file` und `--command-file` mit privaten lokalen Dateien; ein Schreibauftrag wird genau einmal abgeschickt.

Der Updatehelfer bricht bei gemeldeter aktiver Heizung, Rauch, Timer oder Automatik ab. Nach Ende des Vorgangs erneut ausführen.
