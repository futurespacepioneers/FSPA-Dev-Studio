// Step 6 (Pico W C++): Wi-Fi Connection & mDNS
#include <WiFi.h>
#include <LEAmDNS.h>

const char* ssid = "YOUR_WIFI_SSID";
const char* password = "YOUR_WIFI_PASSWORD";

void setup() {
  Serial.begin(115200);
  WiFi.begin(ssid, password);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\nWiFi connected successfully!");
  Serial.print("IP Address: ");
  Serial.println(WiFi.localIP());
  if (MDNS.begin("mysatellite")) {
    Serial.println("mDNS responder started: http://mysatellite.local");
  }
}

void loop() {
  MDNS.update();
}
