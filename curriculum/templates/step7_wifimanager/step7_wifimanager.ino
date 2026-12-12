// Step 7: Dynamic Wi-Fi Provisioning Test
#include <WiFi.h>
#include <WiFiManager.h>

void setup() {
  Serial.begin(115200);

  // Set STA mode explicitly to prevent phy initialization issues
  WiFi.mode(WIFI_STA);

  WiFiManager wm;

  // Auto-connect to saved WiFi or launch captive portal AP
  bool res = wm.autoConnect("ESP32_Satellite_Config", "password123");

  if (!res) {
    Serial.println("Failed to connect or hit portal timeout. Restarting...");
    ESP.restart();
  } else {
    Serial.println("WiFi Connected successfully via WiFiManager!");
    Serial.print("IP Address: ");
    Serial.println(WiFi.localIP());
  }
}

void loop() {
  // Nothing to do here
}
