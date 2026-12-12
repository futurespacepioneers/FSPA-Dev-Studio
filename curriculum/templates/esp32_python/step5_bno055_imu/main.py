# Step 5 (ESP32 MicroPython): BNO055 9-DOF IMU Telemetry over I2C
import struct
import time
from machine import Pin, I2C

BNO055_ADDR = 0x28
OPR_MODE_REG = 0x3D
NDOF_MODE = 0x0C
EULER_H_LSB = 0x1A

i2c = I2C(0, sda=Pin(21), scl=Pin(22), freq=400000)

if BNO055_ADDR not in i2c.scan():
    raise RuntimeError("BNO055 not detected! Check SDA=21, SCL=22 wiring.")

# Switch to NDOF fusion mode
i2c.writeto_mem(BNO055_ADDR, OPR_MODE_REG, bytes([NDOF_MODE]))
time.sleep_ms(30)
print("BNO055 Sensor Initialized Successfully!")

while True:
    raw = i2c.readfrom_mem(BNO055_ADDR, EULER_H_LSB, 6)
    h, r, p = struct.unpack("<hhh", raw)
    print(f"Heading: {h / 16.0:.1f} deg | Roll: {r / 16.0:.1f} deg | Pitch: {p / 16.0:.1f} deg")
    time.sleep_ms(250)
