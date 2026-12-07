// ---------------------------------------------------------------------------
// ESP32 + AM2301 (DHT21) -> MQTT -> Dashboard HVAC (TCC)
//
// Publica no mesmo broker/topico que a dashboard ("Sensor ao vivo") e o
// backend (mqttBridge.js) ja assinam:
//   broker: broker.hivemq.com:1883
//   topico: tcc-hvac-kaue/airquality
//   payload: {"temperature":24.3,"humidity":55.1,"status":0}
//
// Bibliotecas (Arduino IDE > Gerenciador de Bibliotecas):
//   - "DHT sensor library" (Adafruit)  + "Adafruit Unified Sensor"
//   - "PubSubClient" (Nick O'Leary)
//
// Ligacao do AM2301 (fios do sensor):
//   Vermelho -> 3V3 do ESP32
//   Preto    -> GND
//   Amarelo  -> GPIO 4 (DATA)   + resistor de 10k entre DATA e 3V3 (pull-up)
// ---------------------------------------------------------------------------

#include <WiFi.h>
#include <PubSubClient.h>
#include <DHT.h>

// ======= CONFIGURE AQUI =====================================================
const char* WIFI_SSID     = "SEU_WIFI";
const char* WIFI_PASSWORD = "SUA_SENHA";

const char* MQTT_HOST  = "broker.hivemq.com";
const int   MQTT_PORT  = 1883;
const char* MQTT_TOPIC = "tcc-hvac-kaue/airquality";   // igual ao da dashboard

#define DHT_PIN   4        // GPIO ligado ao fio amarelo (DATA)
#define DHT_TYPE  DHT21    // AM2301 = DHT21

const unsigned long INTERVALO_MS = 5000;   // contrato: a cada 3-5 s (AM2301: minimo 2 s)

// Faixas de referencia (mesmas da pagina Sensor ao vivo) para o campo "status"
const float TEMP_MIN = 20.0, TEMP_MAX = 26.0;
const float UMI_MIN  = 40.0, UMI_MAX  = 60.0;
// ============================================================================

DHT dht(DHT_PIN, DHT_TYPE);
WiFiClient wifiClient;
PubSubClient mqtt(wifiClient);
unsigned long ultimoEnvio = 0;
String clientId;

// 0 = normal, 1 = alerta (perto do limite), 2 = perigo (fora da faixa)
int calcularStatus(float t, float h) {
  if (t < TEMP_MIN || t > TEMP_MAX || h < UMI_MIN || h > UMI_MAX) return 2;
  if (t < TEMP_MIN + 1 || t > TEMP_MAX - 1 || h < UMI_MIN + 5 || h > UMI_MAX - 5) return 1;
  return 0;
}

void conectarWiFi() {
  if (WiFi.status() == WL_CONNECTED) return;
  Serial.printf("Conectando ao Wi-Fi \"%s\"", WIFI_SSID);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.print("\nWi-Fi OK, IP: ");
  Serial.println(WiFi.localIP());
}

void conectarMQTT() {
  while (!mqtt.connected()) {
    Serial.print("Conectando ao MQTT... ");
    if (mqtt.connect(clientId.c_str())) {
      Serial.println("OK");
    } else {
      Serial.printf("falhou (rc=%d), tentando em 3 s\n", mqtt.state());
      delay(3000);
    }
  }
}

void setup() {
  Serial.begin(115200);
  delay(200);
  Serial.println("\n== ESP32 + AM2301 -> MQTT ==");

  dht.begin();

  // clientId unico: o broker publico derruba clientes com o mesmo id
  clientId = "tcc-esp32-am2301-" + String((uint32_t)ESP.getEfuseMac(), HEX);

  conectarWiFi();
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
}

void loop() {
  conectarWiFi();
  if (!mqtt.connected()) conectarMQTT();
  mqtt.loop();

  if (millis() - ultimoEnvio < INTERVALO_MS) return;
  ultimoEnvio = millis();

  float h = dht.readHumidity();
  float t = dht.readTemperature();   // Celsius

  if (isnan(h) || isnan(t)) {
    Serial.println("Falha ao ler o AM2301 (confira fios, pino e resistor de pull-up)");
    return;   // nao publica leitura invalida
  }

  char payload[96];
  snprintf(payload, sizeof(payload),
           "{\"temperature\":%.1f,\"humidity\":%.1f,\"status\":%d}",
           t, h, calcularStatus(t, h));

  bool ok = mqtt.publish(MQTT_TOPIC, payload);
  Serial.printf("%s -> %s %s\n", MQTT_TOPIC, payload, ok ? "" : "(FALHA ao publicar)");
}
