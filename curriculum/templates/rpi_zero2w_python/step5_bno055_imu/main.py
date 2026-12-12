# Step 5 (Raspberry Pi Zero 2 W Python 3): BNO055 9-DOF IMU Telemetry (I2C1 GPIO 2/3)
import struct
import time
from smbus2 import SMBus

BNO055_ADDR = 0x28
bus = SMBus(1)
bus.write_byte_data(BNO055_ADDR, 0x3D, 0x0C)  # NDOF mode
time.sleep(0.03)
print("BNO055 Sensor Initialized Successfully!")

while True:
    data = bytes(bus.read_i2c_block_data(BNO055_ADDR, 0x1A, 6))
    h, r, p = struct.unpack("<hhh", data)
    print(f"Heading: {h / 16.0:.1f} deg | Roll: {r / 16.0:.1f} deg | Pitch: {p / 16.0:.1f} deg")
    time.sleep(0.25)
