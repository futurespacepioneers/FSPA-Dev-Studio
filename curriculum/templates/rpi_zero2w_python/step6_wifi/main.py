# Step 6 (Raspberry Pi Zero 2 W Python 3): Verify Wi-Fi & mDNS Hostname
import socket

hostname = socket.gethostname()
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
try:
    s.connect(("8.8.8.8", 80))
    ip = s.getsockname()[0]
finally:
    s.close()

print("WiFi connected successfully!")
print("Hostname:", f"{hostname}.local")
print("IP Address:", ip)
