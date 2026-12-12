// Step 8: Modular Satellite Control API Firmware (No Embedded HTML!)
// Frontend UI runs locally inside FSPA Dev Studio and connects via HTTP REST + WebSocket.

#include <WiFi.h>
#include <WiFiManager.h>
#include <ESPAsyncWebServer.h>
#include <ESP32Servo.h>
#include <Preferences.h>
#include <ESPmDNS.h>
#include <Wire.h>
#include <Adafruit_Sensor.h>
#include <Adafruit_BNO055.h>
#include <utility/imumaths.h>
#include <Adafruit_NeoPixel.h>
#include <ArduinoJson.h>

// Onboard WS2812B RGB LEDs
const int RGB_LED_PIN = 16;
const int NUM_LEDS = 4;
Adafruit_NeoPixel strip(NUM_LEDS, RGB_LED_PIN, NEO_GRB + NEO_KHZ800);

// Dual Servos (Solar Panel Actuators)
const int SERVO_PIN1 = 26;
const int SERVO_PIN2 = 33;
Servo myServo1;
Servo myServo2;
Preferences preferences;

// BNO055 9-DOF IMU Sensor (Address 0x28 on I2C Pins 21 & 22)
Adafruit_BNO055 bno = Adafruit_BNO055(55, 0x28, &Wire);
bool imuOnline = false;

// Maker-ESP32 H-Bridge Motor Driver Pins (M1, M2, M3)
const int M1_A = 27, M1_B = 13;
const int M2_A = 4,  M2_B = 2;
const int M3_A = 17, M3_B = 12;

AsyncWebServer server(80);
AsyncWebSocket ws("/ws");

// Live Actuator & Sensor State
int currentAngle1 = 90, targetAngle1 = 90;
int currentAngle2 = 90, targetAngle2 = 90;
int motorSpeeds[3] = {0, 0, 0};
float latestHeading = 0.0, latestRoll = 0.0, latestPitch = 0.0;

// Hot-Configurable Settings (changeable via /api/config without reflashing!)
unsigned long moveInterval = 25;
unsigned long imuInterval = 250;
int servoMinAngle = 0;
int servoMaxAngle = 180;
uint8_t ledR = 0, ledG = 173, ledB = 181;

unsigned long lastMoveTime = 0;
unsigned long lastImuTime = 0;
bool saveNeeded = false;

void setAllLeds(uint8_t r, uint8_t g, uint8_t b) {
  for (int i = 0; i < NUM_LEDS; i++) {
    strip.setPixelColor(i, strip.Color(r, g, b));
  }
  strip.show();
}

void driveMotor(int pinA, int pinB, int speed) {
  if (speed > 0) {
    ledcWrite(pinA, speed);
    ledcWrite(pinB, 0);
  } else if (speed < 0) {
    ledcWrite(pinA, 0);
    ledcWrite(pinB, -speed);
  } else {
    ledcWrite(pinA, 0);
    ledcWrite(pinB, 0);
  }
}

void setMotorByIndex(int idx, int effectiveSpeed) {
  effectiveSpeed = constrain(effectiveSpeed, -255, 255);
  motorSpeeds[idx] = effectiveSpeed;
  if (idx == 0) driveMotor(M1_A, M1_B, effectiveSpeed);
  else if (idx == 1) driveMotor(M2_A, M2_B, effectiveSpeed);
  else if (idx == 2) driveMotor(M3_A, M3_B, effectiveSpeed);
}

void emergencyStopAll() {
  setMotorByIndex(0, 0);
  setMotorByIndex(1, 0);
  setMotorByIndex(2, 0);
  setAllLeds(255, 40, 40);
  Serial.println("EMERGENCY STOP TRIGGERED: All motors halted.");
  ws.textAll("ESTOP:OK");
}

String buildStatusJson() {
  JsonDocument doc;
  doc["device"] = "NULLLAB Maker-ESP32";
  doc["hostname"] = "mysatellite.local";
  doc["ip"] = WiFi.localIP().toString();
  doc["rssi"] = WiFi.RSSI();
  doc["freeHeap"] = ESP.getFreeHeap();

  JsonObject imu = doc["imu"].to<JsonObject>();
  imu["connected"] = imuOnline;
  imu["heading"] = latestHeading;
  imu["roll"] = latestRoll;
  imu["pitch"] = latestPitch;

  JsonObject servos = doc["servos"].to<JsonObject>();
  servos["servo1"] = currentAngle1;
  servos["servo2"] = currentAngle2;

  JsonObject motors = doc["motors"].to<JsonObject>();
  motors["M1"] = motorSpeeds[0];
  motors["M2"] = motorSpeeds[1];
  motors["M3"] = motorSpeeds[2];

  JsonObject cfg = doc["config"].to<JsonObject>();
  cfg["imuIntervalMs"] = imuInterval;
  cfg["servoMoveIntervalMs"] = moveInterval;
  cfg["servoMinAngle"] = servoMinAngle;
  cfg["servoMaxAngle"] = servoMaxAngle;
  JsonArray led = cfg["ledColor"].to<JsonArray>();
  led.add(ledR);
  led.add(ledG);
  led.add(ledB);

  String out;
  serializeJson(doc, out);
  return out;
}

void applyConfigJson(JsonDocument &doc) {
  if (!doc["imuIntervalMs"].isNull()) {
    imuInterval = constrain(doc["imuIntervalMs"].as<int>(), 50, 2000);
    preferences.putULong("imuInt", imuInterval);
  }
  if (!doc["servoMoveIntervalMs"].isNull()) {
    moveInterval = constrain(doc["servoMoveIntervalMs"].as<int>(), 5, 200);
    preferences.putULong("moveInt", moveInterval);
  }
  if (!doc["servoMinAngle"].isNull()) {
    servoMinAngle = constrain(doc["servoMinAngle"].as<int>(), 0, 170);
    preferences.putInt("sMin", servoMinAngle);
  }
  if (!doc["servoMaxAngle"].isNull()) {
    servoMaxAngle = constrain(doc["servoMaxAngle"].as<int>(), servoMinAngle + 10, 180);
    preferences.putInt("sMax", servoMaxAngle);
  }
  if (doc["ledColor"].is<JsonArray>()) {
    JsonArray arr = doc["ledColor"].as<JsonArray>();
    if (arr.size() >= 3) {
      ledR = constrain(arr[0].as<int>(), 0, 255);
      ledG = constrain(arr[1].as<int>(), 0, 255);
      ledB = constrain(arr[2].as<int>(), 0, 255);
      setAllLeds(ledR, ledG, ledB);
    }
  }
}

void handleWebSocketMessage(void *arg, uint8_t *data, size_t len) {
  AwsFrameInfo *info = (AwsFrameInfo*)arg;
  if (!(info->final && info->index == 0 && info->len == len && info->opcode == WS_TEXT)) {
    return;
  }

  data[len] = 0;
  String msg = String((char*)data);

  if (msg == "ESTOP:ALL") {
    emergencyStopAll();
    return;
  }

  int firstColon = msg.indexOf(':');
  if (firstColon <= 0) return;

  String prefix = msg.substring(0, firstColon);
  if (prefix == "SERVO") {
    int secondColon = msg.indexOf(':', firstColon + 1);
    int thirdColon = msg.indexOf(':', secondColon + 1);
    int servoId = msg.substring(firstColon + 1, secondColon).toInt();
    int val = msg.substring(secondColon + 1, thirdColon).toInt();
    int sync = msg.substring(thirdColon + 1).toInt();

    val = constrain(val, servoMinAngle, servoMaxAngle);
    if (sync == 1) {
      targetAngle1 = val;
      targetAngle2 = val;
    } else {
      if (servoId == 1) targetAngle1 = val;
      if (servoId == 2) targetAngle2 = val;
    }
  } else if (prefix == "M1" || prefix == "M2" || prefix == "M3") {
    int secondColon = msg.indexOf(':', firstColon + 1);
    String direction = msg.substring(firstColon + 1, secondColon);
    int speed = constrain(msg.substring(secondColon + 1).toInt(), 0, 255);

    int effectiveSpeed = 0;
    if (direction == "FWD") effectiveSpeed = speed;
    else if (direction == "REV") effectiveSpeed = -speed;

    int idx = (prefix == "M1") ? 0 : (prefix == "M2" ? 1 : 2);
    setMotorByIndex(idx, effectiveSpeed);
  } else if (prefix == "LED") {
    int c2 = msg.indexOf(':', firstColon + 1);
    int c3 = msg.indexOf(':', c2 + 1);
    if (c2 > 0 && c3 > 0) {
      ledR = constrain(msg.substring(firstColon + 1, c2).toInt(), 0, 255);
      ledG = constrain(msg.substring(c2 + 1, c3).toInt(), 0, 255);
      ledB = constrain(msg.substring(c3 + 1).toInt(), 0, 255);
      setAllLeds(ledR, ledG, ledB);
    }
  }
}

void onEvent(AsyncWebSocket *server, AsyncWebSocketClient *client, AwsEventType type,
             void *arg, uint8_t *data, size_t len) {
  if (type == WS_EVT_CONNECT) {
    client->text("SERVO:" + String(currentAngle1) + ":" + String(currentAngle2));
  } else if (type == WS_EVT_DATA) {
    handleWebSocketMessage(arg, data, len);
  }
}

void setup() {
  Serial.begin(115200);

  strip.begin();
  strip.clear();
  strip.show();

  Wire.begin(21, 22);

  // Restore saved angles and hot-config parameters from NVS
  preferences.begin("servostore", false);
  currentAngle1 = preferences.getInt("pos1", 90);
  currentAngle2 = preferences.getInt("pos2", 90);
  targetAngle1 = currentAngle1;
  targetAngle2 = currentAngle2;
  imuInterval = preferences.getULong("imuInt", 250);
  moveInterval = preferences.getULong("moveInt", 25);
  servoMinAngle = preferences.getInt("sMin", 0);
  servoMaxAngle = preferences.getInt("sMax", 180);

  ESP32PWM::allocateTimer(0);
  ESP32PWM::allocateTimer(1);
  myServo1.setPeriodHertz(50);
  myServo2.setPeriodHertz(50);
  myServo1.attach(SERVO_PIN1, 500, 2400);
  myServo2.attach(SERVO_PIN2, 500, 2400);
  myServo1.write(currentAngle1);
  myServo2.write(currentAngle2);

  ledcAttach(M1_A, 5000, 8); ledcAttach(M1_B, 5000, 8);
  ledcAttach(M2_A, 5000, 8); ledcAttach(M2_B, 5000, 8);
  ledcAttach(M3_A, 5000, 8); ledcAttach(M3_B, 5000, 8);
  emergencyStopAll();
  setAllLeds(0, 0, 0);

  // Step 0: WiFiManager
  WiFi.mode(WIFI_STA);
  strip.setPixelColor(0, strip.Color(127, 127, 0));
  strip.show();

  WiFiManager wm;
  wm.setConnectTimeout(15);
  wm.setConfigPortalTimeout(120);
  Serial.println("WiFiManager starting: Connecting saved Wi-Fi or opening ESP32_Satellite_Config...");
  if (!wm.autoConnect("ESP32_Satellite_Config", "password123")) {
    Serial.println("Wi-Fi connection failed. Restarting...");
    strip.setPixelColor(0, strip.Color(127, 0, 0));
    strip.show();
    delay(3000);
    ESP.restart();
  }
  Serial.print("Wi-Fi Connected! IP Address: ");
  Serial.println(WiFi.localIP());
  strip.setPixelColor(0, strip.Color(0, 127, 0));
  strip.show();

  // Step 1: mDNS
  strip.setPixelColor(1, strip.Color(127, 127, 0));
  strip.show();
  if (MDNS.begin("mysatellite")) {
    Serial.println("mDNS responder started: http://mysatellite.local");
    strip.setPixelColor(1, strip.Color(0, 127, 0));
  } else {
    Serial.println("Error setting up mDNS responder!");
    strip.setPixelColor(1, strip.Color(127, 0, 0));
  }
  strip.show();

  // Step 2: CORS + Async HTTP API & WebSocket
  strip.setPixelColor(2, strip.Color(127, 127, 0));
  strip.show();

  DefaultHeaders::Instance().addHeader("Access-Control-Allow-Origin", "*");
  DefaultHeaders::Instance().addHeader("Access-Control-Allow-Methods", "GET, POST, OPTIONS");
  DefaultHeaders::Instance().addHeader("Access-Control-Allow-Headers", "Content-Type");

  ws.onEvent(onEvent);
  server.addHandler(&ws);

  server.on("/", HTTP_GET, [](AsyncWebServerRequest *request) {
    request->send(200, "application/json",
      "{\"status\":\"online\",\"mode\":\"FSPA Modular Satellite API\",\"ws\":\"/ws\",\"api\":\"/api/status\"}");
  });

  server.on("/api/status", HTTP_GET, [](AsyncWebServerRequest *request) {
    request->send(200, "application/json", buildStatusJson());
  });

  server.on("/api/estop", HTTP_POST, [](AsyncWebServerRequest *request) {
    emergencyStopAll();
    request->send(200, "application/json", "{\"estop\":true}");
  });

  server.on("/api/config", HTTP_POST, [](AsyncWebServerRequest *request) {}, nullptr,
    [](AsyncWebServerRequest *request, uint8_t *data, size_t len, size_t index, size_t total) {
      JsonDocument doc;
      if (deserializeJson(doc, data, len) == DeserializationError::Ok) {
        applyConfigJson(doc);
        request->send(200, "application/json", buildStatusJson());
      } else {
        request->send(400, "application/json", "{\"error\":\"Invalid JSON\"}");
      }
    }
  );

  server.on("/api/servo", HTTP_POST, [](AsyncWebServerRequest *request) {}, nullptr,
    [](AsyncWebServerRequest *request, uint8_t *data, size_t len, size_t index, size_t total) {
      JsonDocument doc;
      if (deserializeJson(doc, data, len) == DeserializationError::Ok) {
        int id = doc["id"] | 1;
        int angle = constrain(doc["angle"] | 90, servoMinAngle, servoMaxAngle);
        bool sync = doc["sync"] | false;
        if (sync) { targetAngle1 = angle; targetAngle2 = angle; }
        else if (id == 1) targetAngle1 = angle;
        else if (id == 2) targetAngle2 = angle;
        request->send(200, "application/json", buildStatusJson());
      } else {
        request->send(400, "application/json", "{\"error\":\"Invalid JSON\"}");
      }
    }
  );

  server.on("/api/motor", HTTP_POST, [](AsyncWebServerRequest *request) {}, nullptr,
    [](AsyncWebServerRequest *request, uint8_t *data, size_t len, size_t index, size_t total) {
      JsonDocument doc;
      if (deserializeJson(doc, data, len) == DeserializationError::Ok) {
        String m = doc["motor"] | "M1";
        String dir = doc["direction"] | "STOP";
        int spd = constrain(doc["speed"] | 0, 0, 255);
        int eff = (dir == "FWD") ? spd : (dir == "REV" ? -spd : 0);
        int idx = (m == "M1") ? 0 : (m == "M2" ? 1 : 2);
        setMotorByIndex(idx, eff);
        request->send(200, "application/json", buildStatusJson());
      } else {
        request->send(400, "application/json", "{\"error\":\"Invalid JSON\"}");
      }
    }
  );

  server.onNotFound([](AsyncWebServerRequest *request) {
    if (request->method() == HTTP_OPTIONS) {
      request->send(204);
    } else {
      request->send(404, "application/json", "{\"error\":\"Not found\"}");
    }
  });

  server.begin();
  Serial.println("Satellite API & WebSocket server online!");
  strip.setPixelColor(2, strip.Color(0, 127, 0));
  strip.show();

  // Step 3: BNO055 IMU
  strip.setPixelColor(3, strip.Color(127, 127, 0));
  strip.show();
  if (!bno.begin()) {
    Serial.println("Warning: BNO055 not detected at address 0x28!");
    strip.setPixelColor(3, strip.Color(127, 0, 0));
    imuOnline = false;
  } else {
    bno.setExtCrystalUse(true);
    Serial.println("BNO055 initialized successfully!");
    strip.setPixelColor(3, strip.Color(0, 127, 0));
    imuOnline = true;
  }
  strip.show();

  delay(1000);
  strip.clear();
  strip.show();
}

void loop() {
  ws.cleanupClients();
  unsigned long now = millis();

  if (now - lastMoveTime >= moveInterval) {
    lastMoveTime = now;
    bool moved = false;

    if (currentAngle1 != targetAngle1) {
      currentAngle1 += (currentAngle1 < targetAngle1) ? 1 : -1;
      myServo1.write(currentAngle1);
      moved = true;
    }
    if (currentAngle2 != targetAngle2) {
      currentAngle2 += (currentAngle2 < targetAngle2) ? 1 : -1;
      myServo2.write(currentAngle2);
      moved = true;
    }

    if (moved) {
      ws.textAll("SERVO:" + String(currentAngle1) + ":" + String(currentAngle2));
      saveNeeded = true;
    } else if (saveNeeded) {
      preferences.putInt("pos1", currentAngle1);
      preferences.putInt("pos2", currentAngle2);
      saveNeeded = false;
    }
  }

  if (imuOnline && (now - lastImuTime >= imuInterval)) {
    lastImuTime = now;
    sensors_event_t event;
    bno.getEvent(&event, Adafruit_BNO055::VECTOR_EULER);
    latestHeading = event.orientation.x;
    latestRoll = event.orientation.y;
    latestPitch = event.orientation.z;

    String imuMsg = "IMU:" + String(latestHeading, 1) + ":" +
                    String(latestRoll, 1) + ":" + String(latestPitch, 1);
    ws.textAll(imuMsg);
  }
}
