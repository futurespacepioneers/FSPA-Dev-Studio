# Step 6 (ESP32 MicroPython): Wi-Fi Station Connection
import time
import network

WIFI_SSID = "YOUR_WIFI_SSID"
WIFI_PASSWORD = "YOUR_WIFI_PASSWORD"

wlan = network.WLAN(network.STA_IF)
wlan.active(True)
wlan.config(dhcp_hostname="mysatellite")
wlan.connect(WIFI_SSID, WIFI_PASSWORD)

print("Connecting to", WIFI_SSID)
while not wlan.isconnected():
    time.sleep(0.5)
    print(".", end="")

ip = wlan.ifconfig()[0]
print("\nWiFi connected successfully!")
print("IP Address:", ip)
