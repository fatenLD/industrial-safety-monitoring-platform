// ESP32 + DHT22 (température) + MQ-2 (gaz) -> MQTT sur WebSocket sécurisé (wss)
// Bibliothèques : DHT sensor library (Adafruit). Le client MQTT (esp-mqtt) est inclus dans le core ESP32 3.x.
// Câblage :
//   DHT22 DATA -> GPIO 23
//   MQ-2 AO    -> GPIO 34 via un pont diviseur (AO peut monter à 5 V, l'ESP32 supporte 3,3 V max)
//   LED/buzzer -> GPIO 2
#include <WiFi.h>
#include <DHT.h>
#include <mqtt_client.h>
#include "esp_crt_bundle.h"

const char* WIFI_SSID = "WIFI-ENS";
const char* WIFI_PASS = "";

// URL publique du tunnel Cloudflare (pas d'IP locale, pas de http://)
//const char* MQTT_URI  = "wss://mqtt.example.com:443/mqtt";
const char* MQTT_URI  = "wss://mqtt.fribebetoon.com:443/mqtt";
const char* MQTT_USER = "esp32";
const char* MQTT_PASS = "Esp2026Usine";
const char* SERIAL_NO = "ESP32-001";       // unique pour chaque carte
const char* NOM       = "Atelier 1";

const int PIN_DHT = 23, PIN_GAZ = 34, PIN_ALARME = 2;
const int GAZ_DANGER = 2000;               // même valeur que dans main.py
const float TEMP_DANGER = 27;

DHT dht(PIN_DHT, DHT22);
esp_mqtt_client_handle_t client = nullptr;
volatile bool mqttConnecte = false;
String topicMesures, topicStatut;
unsigned long dernierEnvoi = 0;

void onMqttEvent(void*, esp_event_base_t, int32_t id, void*) {
  switch (id) {
    case MQTT_EVENT_CONNECTED:
      mqttConnecte = true;
      esp_mqtt_client_publish(client, topicStatut.c_str(), "online", 0, 1, true);
      Serial.println("MQTT connecté");
      break;
    case MQTT_EVENT_DISCONNECTED:
      mqttConnecte = false;
      Serial.println("MQTT déconnecté");
      break;
    case MQTT_EVENT_ERROR:
      Serial.println("Erreur MQTT (TLS, identifiants ou réseau)");
      break;
  }
}

void demarrerMqtt() {
  esp_mqtt_client_config_t cfg = {};
  cfg.broker.address.uri = MQTT_URI;
  cfg.broker.verification.crt_bundle_attach = esp_crt_bundle_attach;  // vérifie le certificat Cloudflare
  cfg.credentials.username = MQTT_USER;
  cfg.credentials.client_id = SERIAL_NO;
  cfg.credentials.authentication.password = MQTT_PASS;
  cfg.session.keepalive = 15;
  cfg.session.last_will.topic = topicStatut.c_str();
  cfg.session.last_will.msg = "offline";
  cfg.session.last_will.qos = 1;
  cfg.session.last_will.retain = true;
  cfg.network.reconnect_timeout_ms = 5000;

  client = esp_mqtt_client_init(&cfg);
  esp_mqtt_client_register_event(client, MQTT_EVENT_ANY, onMqttEvent, nullptr);
  esp_mqtt_client_start(client);  // gère seul les reconnexions
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_ALARME, OUTPUT);
  dht.begin();
  topicMesures = String("usine/capteurs/") + SERIAL_NO + "/mesures";
  topicStatut  = String("usine/capteurs/") + SERIAL_NO + "/statut";
  WiFi.begin(WIFI_SSID, WIFI_PASS);
}

void loop() {
  // Le client MQTT ne démarre qu'une fois le Wi-Fi connecté ; l'alarme locale fonctionne sans réseau
  if (!client && WiFi.status() == WL_CONNECTED) {
    configTime(0, 0, "pool.ntp.org");
    demarrerMqtt();
  }

  if (millis() - dernierEnvoi >= 2000) {
    dernierEnvoi = millis();
    float t = dht.readTemperature();
    int gaz = analogRead(PIN_GAZ);          // 0-4095, valeur brute

    digitalWrite(PIN_ALARME, gaz >= GAZ_DANGER || (!isnan(t) && t >= TEMP_DANGER));

    String json = String("{\"name\":\"") + NOM + "\",\"gas\":" + gaz;
    if (!isnan(t)) json += String(",\"temperature\":") + String(t, 1);
    json += "}";
    Serial.println(json);
    if (mqttConnecte) esp_mqtt_client_publish(client, topicMesures.c_str(), json.c_str(), 0, 0, false);
  }
}