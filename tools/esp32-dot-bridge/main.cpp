/*
 * esp32-dot-bridge — puente UART <-> TCP para el Echo Dot 4 (brownie, MT8512)
 *
 * Cableado (NO conectar VCC en ningun caso, el Dot se alimenta solo):
 *   Dot TX  -> GPIO16 (RX2)   [ESP32 clasico]
 *   Dot RX  -> GPIO17 (TX2)
 *   GND     -> GND
 *
 *   ESP32-S3: Dot TX -> GPIO4, Dot RX -> GPIO5, GND -> GND
 *
 * Uso:
 *   1. Al arrancar sin WiFi guardada, crea la red "dotbridge" / "dotbridge123"
 *      y un formulario web en http://192.168.4.1 para meter SSID y clave.
 *   2. Ya en tu red, conectate desde el servidor:  nc <ip> 2323
 *   3. Todo lo que llegue del Dot sale por el socket y viceversa.
 *
 * Borrar credenciales: mantener GPIO0 (boton BOOT) pulsado al arrancar 3 s.
 */

#include <WiFi.h>
#include <WebServer.h>
#include <Preferences.h>
#include <ArduinoOTA.h>

#ifdef BOARD_S3
  #define PIN_DOT_RX 4
  #define PIN_DOT_TX 5
  #define UART_NUM   1
#else
  #define PIN_DOT_RX 16
  #define PIN_DOT_TX 17
  #define UART_NUM   2
#endif

#ifndef BRIDGE_BAUD
  #define BRIDGE_BAUD 115200
#endif

#define CFG_AP_SSID  "dotbridge"
#define CFG_AP_PASS  "dotbridge123"
#define OTA_HOSTNAME "dotbridge"
#define OTA_PASS     "dotbridge"
#define BRIDGE_PORT  2323
#define WIFI_TIMEOUT_MS 20000

HardwareSerial  DotSerial(UART_NUM);
WiFiServer      bridge(BRIDGE_PORT);
WebServer       web(80);
Preferences     prefs;

bool     configMode = false;
WiFiClient client;

// ---------------------------------------------------------------- config web

const char PAGE_FORM[] PROGMEM = R"HTML(<!DOCTYPE html><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>dotbridge</title>
<style>body{font-family:system-ui;background:#111;color:#eee;padding:1.2em;max-width:420px;margin:auto}
input{width:100%;padding:.7em;margin:.4em 0;border-radius:8px;border:1px solid #444;background:#222;color:#eee;box-sizing:border-box}
button{width:100%;padding:.8em;margin-top:1em;border:0;border-radius:8px;background:#2d7;color:#000;font-weight:700;font-size:1em}
small{color:#888}</style>
<h2>dotbridge</h2><form method=POST action=/save>
<input name=s placeholder="SSID" required>
<input name=p type=password placeholder="Clave WiFi">
<button>Guardar y reiniciar</button></form>
<small>Se guarda en NVS. GPIO0 al arrancar borra todo.</small>)HTML";

String pageStatus(const String &msg) {
  String h = F("<!DOCTYPE html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>");
  h += F("<body style='font-family:system-ui;background:#111;color:#eee;padding:1.2em'>");
  h += msg;
  h += F("<p><a style='color:#2d7' href='/'>Volver</a></p>");
  return h;
}

void startConfigAP() {
  configMode = true;
  WiFi.mode(WIFI_AP);
  WiFi.softAP(CFG_AP_SSID, CFG_AP_PASS);
  Serial.println(F("[cfg] AP 'dotbridge' abierto en 192.168.4.1"));

  web.on("/", HTTP_GET, []() { web.send(200, "text/html", PAGE_FORM); });
  web.on("/save", HTTP_POST, []() {
    String s = web.arg("s");
    String p = web.arg("p");
    s.trim();
    if (s.isEmpty()) { web.send(400, "text/html", pageStatus("SSID vacio.")); return; }
    prefs.begin("wifi", false);
    prefs.putString("ssid", s);
    prefs.putString("pass", p);
    prefs.end();
    web.send(200, "text/html", pageStatus("<h3>Guardado</h3><p>Reiniciando...</p>"));
    delay(800);
    ESP.restart();
  });
  web.onNotFound([]() { web.send(200, "text/html", PAGE_FORM); });
  web.begin();
}

// ---------------------------------------------------------------------- wifi

bool connectWiFi() {
  prefs.begin("wifi", true);
  String ssid = prefs.getString("ssid", "");
  String pass = prefs.getString("pass", "");
  prefs.end();
  if (ssid.isEmpty()) return false;

  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);
  WiFi.setTxPower(WIFI_POWER_19_5dBm);
  WiFi.begin(ssid.c_str(), pass.c_str());

  uint32_t t0 = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t0 < WIFI_TIMEOUT_MS) {
    delay(250);
    Serial.print('.');
  }
  Serial.println();
  return WiFi.status() == WL_CONNECTED;
}

// ----------------------------------------------------------------------- ota

void startOTA() {
  ArduinoOTA.setHostname(OTA_HOSTNAME);
  ArduinoOTA.setPassword(OTA_PASS);
  ArduinoOTA.setPort(3232);
  ArduinoOTA.onStart([]() {
    Serial.printf("[ota] inicio (%s)\n",
                  ArduinoOTA.getCommand() == U_FLASH ? "firmware" : "filesystem");
  });
  ArduinoOTA.onEnd([]() { Serial.println(F("[ota] fin, reiniciando")); });
  ArduinoOTA.onProgress([](unsigned int p, unsigned int t) {
    Serial.printf("[ota] %u%%\r", (p * 100) / t);
  });
  ArduinoOTA.onError([](ota_error_t e) {
    Serial.printf("[ota] error %u\n", e);
  });
  ArduinoOTA.begin();
  Serial.printf("[ota] activo: %s.local puerto 3232 (clave '%s')\n",
                OTA_HOSTNAME, OTA_PASS);
}

// -------------------------------------------------------------------- bridge

void pumpBridge() {
  if (!client) {
    WiFiClient nc = bridge.available();
    if (nc) {
      client = nc;
      client.setNoDelay(true);
      Serial.print(F("[net] cliente conectado desde "));
      Serial.println(client.remoteIP());
    }
    return;
  }

  if (!client.connected()) {
    client.stop();
    Serial.println(F("[net] cliente desconectado"));
    return;
  }

  // Dot -> red
  int avail = DotSerial.available();
  if (avail > 0) {
    if (avail > 1024) avail = 1024;
    uint8_t buf[1024];
    int n = DotSerial.read(buf, avail);
    if (n > 0) {
      client.write(buf, n);
      // espejo por USB solo si el baud permite seguirlo
      #if BRIDGE_BAUD <= 115200
        Serial.write(buf, n);
      #endif
    }
  }

  // red -> Dot
  int navail = client.available();
  if (navail > 0) {
    if (navail > 1024) navail = 1024;
    uint8_t buf[1024];
    int n = client.read(buf, navail);
    if (n > 0) DotSerial.write(buf, n);
  }
}

// ---------------------------------------------------------------------- main

void setup() {
  Serial.begin(115200);
  delay(200);
  Serial.println(F("\n\n=== dotbridge / Echo Dot 4 ==="));

  pinMode(0, INPUT_PULLUP);
  if (digitalRead(0) == LOW) {          // GPIO0 pulsado: borrar credenciales
    Serial.println(F("[cfg] GPIO0 pulsado -> borrando credenciales"));
    prefs.begin("wifi", false);
    prefs.clear();
    prefs.end();
    delay(1500);
  }

  DotSerial.begin(BRIDGE_BAUD, SERIAL_8N1, PIN_DOT_RX, PIN_DOT_TX);
  DotSerial.setRxBufferSize(8192);
  Serial.printf("[uart] baud=%d  RX=GPIO%d  TX=GPIO%d\n",
                BRIDGE_BAUD, PIN_DOT_RX, PIN_DOT_TX);

  if (!connectWiFi()) {
    startConfigAP();
    return;
  }

  Serial.print(F("[net] IP: "));
  Serial.println(WiFi.localIP());
  bridge.begin();
  bridge.setNoDelay(true);
  Serial.printf("[net] escuchando en %s:%d\n",
                WiFi.localIP().toString().c_str(), BRIDGE_PORT);

  startOTA();
}

void loop() {
  if (configMode) {
    web.handleClient();
    return;
  }
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println(F("[net] WiFi caido, reintentando"));
    WiFi.reconnect();
    delay(1000);
    return;
  }
  ArduinoOTA.handle();
  pumpBridge();
}
