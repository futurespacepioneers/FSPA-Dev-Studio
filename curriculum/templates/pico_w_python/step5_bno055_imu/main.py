# Step 5 (Pico W MicroPython): BNO055 9-DOF IMU Telemetry (I2C0 GP4/GP5)
import struct
import time
from machine import Pin, I2C

BNO055_ADDR = 0x28
i2c = I2C(0, sda=Pin(4), scl=Pin(5), freq=400000)

if BNO055_ADDR not in i2c.scan():
    raise RuntimeError("BNO055 not detected! Check SDA=GP4, SCL=GP5.")

i2c.writeto_mem(BNO055_ADDR, 0x3D, b"\x0C")
time.sleep_ms(30)
print("BNO055 Sensor Initialized Successfully!")

while True:
    raw = i2c.readfrom_mem(BNO055_ADDR, 0x1A, 6)
    h, r, p = struct.unpack("<hhh", raw)
    print(f"Heading: {h / 16.0:.1f} deg | Roll: {r / 16.0:.1f} deg | Pitch: {p / 16.0:.1f} deg")
    time.sleep_ms(250)
