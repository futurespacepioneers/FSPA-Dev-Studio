# Step 2 (ESP32 MicroPython): Hello World RGB LEDs & Serial Output
import time
import machine
import neopixel

RGB_LED_PIN = 16
NUM_LEDS = 4
np = neopixel.NeoPixel(machine.Pin(RGB_LED_PIN), NUM_LEDS)

print("Maker-ESP32 System Check: Ready!")

def set_all(r, g, b):
    for i in range(NUM_LEDS):
        np[i] = (r, g, b)
    np.write()

while True:
    set_all(255, 0, 0)
    print("RGB LED Status: RED")
    time.sleep(1)

    set_all(0, 255, 0)
    print("RGB LED Status: GREEN")
    time.sleep(1)

    set_all(0, 0, 255)
    print("RGB LED Status: BLUE")
    time.sleep(1)
