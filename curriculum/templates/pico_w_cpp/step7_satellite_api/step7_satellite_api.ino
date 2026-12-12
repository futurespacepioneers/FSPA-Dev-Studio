// Step 7 (Pico W C++): Standard FSPA Satellite REST API + mDNS Firmware
#include <WiFi.h>
#include <WebServer.h>
#include <LEAmDNS.h>
#include <Servo.h>
#include <Wire.h>
#include <Adafruit_Sensor.h>
#include <Adafruit_BNO055.h>
#include <ArduinoJson.h>

const char* ssid = "YOUR_WIFI_SSID";
const char* password = "YOUR_WIFI_PASSWORD";

Servo myServo1, myServo2;
Adafruit_BNO055 bno = Adafruit_BNO055(55, 0x28, &Wire);
WebServer server(80);

const int M1_A = 18, M1_B = 19;
const int M2_A = 20, M2_B = 21;
const int M3_A = 6,  M3_B = 7;

int angle1 = 90, angle2 = 90;
int motorSpeeds[3] = {0, 0, 0};
bool imuOnline = false;
unsigned long imuIntervalMs = 250;

void driveMotor(int idx, int speed) {
  speed = constrain(speed, -255, 255);
  motorSpeeds[idx] = speed;
  int pinA = (idx == 0) ? M1_A : (idx == 1 ? M2_A : M3_A);
  int pinB = (idx == 0) ? M1_B : (idx == 1 ? M2_B : M3_B);
  if (speed > 0) { analogWrite(pinA, speed); analogWrite(pinB, 0); }
  else if (speed < 0) { analogWrite(pinA, 0); analogWrite(pinB, -speed); }
  else { analogWrite(pinA, 0); analogWrite(pinB, 0); }
}

void sendCors() {
  server.sendHeader("Access-Control-Allow-Origin", "*");
  server.sendHeader("Access-Control-Allow-Methods", "GET, POST, OPTIONS");
  server.sendHeader("Access-Control-Allow-Headers", "Content-Type");
}

String buildStatus() {
  JsonDocument doc;
  doc["device"] = "Raspberry Pi Pico W (C++)";
  doc["ip"] = WiFi.localIP().toString();
  JsonObject imu = doc["imu"].to<JsonObject>();
  imu["connected"] = imuOnline;
  if (imuOnline) {
    sensors_event_t ev;
    bno.getEvent(&ev, Adafruit_BNO055::VECTOR_EULER);
    imu["heading"] = ev.orientation.x;
    imu["roll"] = ev.orientation.y;
    imu["pitch"] = ev.orientation.z;
  }
  doc["servos"]["servo1"] = angle1;
  doc["servos"]["servo2"] = angle2;
  doc["motors"]["M1"] = motorSpeeds[0];
  doc["motors"]["M2"] = motorSpeeds[1];
  doc["motors"]["M3"] = motorSpeeds[2];
  doc["config"]["imuIntervalMs"] = imuIntervalMs;
  String out;
  serializeJson(doc, out);
  return out;
}

void setup() {
  Serial.begin(115200);
  pinMode(LED_BUILTIN, OUTPUT);
  myServo1.attach(14, 500, 2400);
  myServo2.attach(15, 500, 2400);
  myServo1.write(angle1);
  myServo2.write(angle2);

  Wire.setSDA(4); Wire.setSCL(5); Wire.begin();
  imuOnline = bno.begin();
  if (imuOnline) bno.setExtCrystalUse(true);

  WiFi.begin(ssid, password);
  while (WiFi.status() != WL_CONNECTED) delay(500);
  Serial.print("IP Address: "); Serial.println(WiFi.localIP());
  MDNS.begin("mysatellite");

  server.on("/api/status", HTTP_GET, []() { sendCors(); server.send(200, "application/json", buildStatus()); });
  server.on("/api/estop", HTTP_POST, []() {
    sendCors();
    for (int i = 0; i < 3; i++) driveMotor(i, 0);
    server.send(200, "application/json", "{\"estop\":true}");
  });
  server.on("/api/servo", HTTP_POST, []() {
    sendCors();
    JsonDocument doc;
    if (deserializeJson(doc, server.arg("plain")) == DeserializationError::Ok) {
      int id = doc["id"] | 1;
      int a = constrain(doc["angle"] | 90, 0, 180);
      if (doc["sync"] | false) { angle1 = angle2 = a; }
      else if (id == 1) angle1 = a;
      else angle2 = a;
      myServo1.write(angle1); myServo2.write(angle2);
    }
    server.send(200, "application/json", buildStatus());
  });
  server.on("/api/motor", HTTP_POST, []() {
    sendCors();
    JsonDocument doc;
    if (deserializeJson(doc, server.arg("plain")) == DeserializationError::Ok) {
      String m = doc["motor"] | "M1";
      String d = doc["direction"] | "STOP";
      int s = constrain(doc["speed"] | 0, 0, 255);
      int idx = (m == "M1") ? 0 : (m == "M2" ? 1 : 2);
      driveMotor(idx, d == "FWD" ? s : (d == "REV" ? -s : 0));
    }
    server.send(200, "application/json", buildStatus());
  });
  server.on("/api/config", HTTP_POST, []() {
    sendCors();
    JsonDocument doc;
    if (deserializeJson(doc, server.arg("plain")) == DeserializationError::Ok) {
      if (!doc["imuIntervalMs"].isNull()) imuIntervalMs = constrain(doc["imuIntervalMs"].as<int>(), 50, 2000);
    }
    server.send(200, "application/json", buildStatus());
  });
  server.begin();
  Serial.println("Satellite API & WebSocket server online!");
}

void loop() {
  MDNS.update();
  server.handleClient();
}
