# Step 3 (Raspberry Pi Zero 2 W Python 3): Dual Servo Sweep (GPIO 12 & 13)
import time
from gpiozero import AngularServo

servo1 = AngularServo(12, min_angle=0, max_angle=180, min_pulse_width=0.0005, max_pulse_width=0.0024)
servo2 = AngularServo(13, min_angle=0, max_angle=180, min_pulse_width=0.0005, max_pulse_width=0.0024)

print("Sweeping servos...")

while True:
    for pos in range(0, 181, 10):
        servo1.angle = pos
        servo2.angle = pos
        time.sleep(0.05)
    for pos in range(180, -1, -10):
        servo1.angle = pos
        servo2.angle = pos
        time.sleep(0.05)
