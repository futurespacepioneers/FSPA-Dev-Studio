# Step 2 (Pico W MicroPython): Onboard LED & Serial Telemetry
import time
from machine import Pin

led = Pin("LED", Pin.OUT)
print("Pico W System Check: Ready!")

while True:
    led.value(1)
    print("Pico W LED Status: ON")
    time.sleep(1)

    led.value(0)
    print("Pico W LED Status: OFF")
    time.sleep(1)
