// ESP32 + DHT22 (température) + MQ-2 (gaz) -> MQTT
// Bibliothèques : PubSubClient, DHT sensor library (Adafruit)
// Câblage :
//   DHT22 DATA -> GPIO 4
//   MQ-2 AO    -> GPIO 34 via un pont diviseur (AO peut monter à 5 V, l'ESP32 supporte 3,3 V max)
//   LED/buzzer -> GPIO 2
#include <WiFi.h>
#include <PubSubClient.h>
#include <DHT.h>

const char* WIFI_SSID = "WIFI-ENS";
const char* WIFI_PASS = "";
const char* MQTT_HOST = "";   // IP du PC qui exécute Mosquitto (pas localhost)
const int   MQTT_PORT = 1883;
const char* MQTT_USER = "esp32";
const char* MQTT_PASS = "Esp2026Usine";
const char* SERIAL_NO = "ESP32-001";       // unique pour chaque carte
const char* NOM       = "Atelier 1";

const int PIN_DHT = 23, PIN_GAZ = 34, PIN_ALARME = 2;
const int GAZ_DANGER = 2000;               // même valeur que dans main.py
const float TEMP_DANGER = 27;

WiFiClient wifi;
PubSubClient mqtt(wifi);
DHT dht(PIN_DHT, DHT22);
String topicMesures, topicStatut;
unsigned long dernierEnvoi = 0, dernierEssai = 0;

void setup() {
  Serial.begin(115200);
  pinMode(PIN_ALARME, OUTPUT);
  dht.begin();
  topicMesures = String("usine/capteurs/") + SERIAL_NO + "/mesures";
  topicStatut  = String("usine/capteurs/") + SERIAL_NO + "/statut";
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
}

void loop() {
  // Reconnexion non bloquante : l'alarme locale doit continuer sans réseau
  if (!mqtt.connected() && millis() - dernierEssai > 5000) {
    dernierEssai = millis();
    if (WiFi.status() != WL_CONNECTED) {
      WiFi.reconnect();
    } else if (mqtt.connect(SERIAL_NO, MQTT_USER, MQTT_PASS,
                            topicStatut.c_str(), 1, true, "offline")) {
      mqtt.publish(topicStatut.c_str(), "online", true);
    }
  }
  mqtt.loop();

  if (millis() - dernierEnvoi >= 2000) {
    dernierEnvoi = millis();
    float t = dht.readTemperature();
    int gaz = analogRead(PIN_GAZ);          // 0-4095, valeur brute

    digitalWrite(PIN_ALARME, gaz >= GAZ_DANGER || (!isnan(t) && t >= TEMP_DANGER));

    String json = String("{\"name\":\"") + NOM + "\",\"gas\":" + gaz;
    if (!isnan(t)) json += String(",\"temperature\":") + String(t, 1);
    json += "}";
    Serial.println(json);
    if (mqtt.connected()) mqtt.publish(topicMesures.c_str(), json.c_str());
  }
}
