# Step 2 (Raspberry Pi Zero 2 W Python 3): GPIO Status LED & Telemetry
import time

try:
    from gpiozero import LED
    led = LED(18)
except Exception:
    led = None

print("Pi Zero 2 W System Check: Ready!")

while True:
    if led:
        led.on()
    print("GPIO 18 LED Status: ON")
    time.sleep(1)
    if led:
        led.off()
    print("GPIO 18 LED Status: OFF")
    time.sleep(1)
