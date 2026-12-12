# Step 6 (Pico W MicroPython): Wi-Fi Connection
import time
import network

WIFI_SSID = "YOUR_WIFI_SSID"
WIFI_PASSWORD = "YOUR_WIFI_PASSWORD"

wlan = network.WLAN(network.STA_IF)
wlan.active(True)
wlan.connect(WIFI_SSID, WIFI_PASSWORD)

print("Connecting to", WIFI_SSID)
while not wlan.isconnected():
    time.sleep(0.5)
    print(".", end="")

print("\nWiFi connected successfully!")
print("IP Address:", wlan.ifconfig()[0])
